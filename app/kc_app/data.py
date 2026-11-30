"""Capa de datos de la App: lee el índice Delta por el SQL warehouse y arma el catálogo.

La lectura (:func:`load_catalog`) depende de Databricks; el armado (:func:`build_catalog`) es
puro y se prueba sin conexión.
"""
import json
import os
import time
from datetime import datetime

REPOS_SQL = """
SELECT repo_name, repo_url, project_name, battlefield, owner, description, published_at,
       n_models, has_readme, doc_health_score, alerts_json
FROM kc_repos
"""
MODELS_SQL = """
SELECT repo_name, model_id, model_name, project, battlefield, status, version, model_type,
       algorithm, framework, owner, metrics_json, has_model_card, has_lineage, lineage_source,
       tech_status, health, alerts_json
FROM kc_models
"""
STATUS_ORDER = ("produccion", "desarrollo", "retirado")


def _num(value):
    """Convierte el texto que devuelve la Statement Execution API en número, o ``None``."""
    return None if value in (None, "") else float(value)


def _flag(value) -> bool:
    return value in (True, "true")


def _text(value):
    """Normaliza los textos vacíos a ``None`` para que la UI muestre un único estado vacío."""
    return value or None


def _days_since(published_at: str | None, now: datetime) -> int | None:
    if not published_at:
        return None
    return (now - datetime.fromisoformat(published_at.replace("Z", "+00:00"))).days


def _project_status(statuses: list[str | None]) -> str | None:
    """Estado del proyecto: el más avanzado de sus modelos según el catálogo (RFC §6.1)."""
    for status in STATUS_ORDER:
        if status in statuses:
            return status
    return None


def build_catalog(repos: list[dict], models: list[dict], now: datetime, stale_days: int) -> dict:
    """Arma la respuesta de ``/api/catalogo`` a partir de las filas del índice.

    :param repos: Filas de ``kc_repos`` (valores como texto, tal como llegan del warehouse).
    :param models: Filas de ``kc_models``.
    :param now: Instante de referencia, con zona horaria, para los días desde la publicación.
    :param stale_days: Días sin publicar a partir de los cuales un proyecto está desactualizado.
    :returns: ``{"repos": [...], "models": [...], "stale_days": int}`` ordenados por nombre.
    """
    by_repo: dict[str, list[dict]] = {}
    out_models = []
    for m in models:
        model = {
            "repo": m["repo_name"], "id": m["model_id"], "name": _text(m["model_name"]),
            "project": _text(m["project"]), "battlefield": _text(m["battlefield"]),
            "status": _text(m["status"]), "version": _text(m["version"]),
            "type": _text(m["model_type"]), "algorithm": _text(m["algorithm"]),
            "framework": _text(m["framework"]), "owner": _text(m["owner"]),
            "metrics": json.loads(m["metrics_json"] or "{}"),
            "has_model_card": _flag(m["has_model_card"]), "has_lineage": _flag(m["has_lineage"]),
            "lineage_source": _text(m["lineage_source"]), "tech_status": m["tech_status"],
            "health": _num(m["health"]), "alerts": json.loads(m["alerts_json"] or "[]"),
        }
        by_repo.setdefault(model["repo"], []).append(model)
        out_models.append(model)

    out_repos = []
    for r in repos:
        own = by_repo.get(r["repo_name"], [])
        days = _days_since(r["published_at"], now)
        stale = days is not None and days > stale_days
        alerts = list(json.loads(r["alerts_json"] or "[]"))
        if stale:
            alerts.append(f"Sin publicar hace más de {stale_days} días.")
        alerts += [f"{m['id']}: {len(m['alerts'])} alerta{'s' if len(m['alerts']) != 1 else ''}."
                   for m in own if m["alerts"]]
        out_repos.append({
            "repo": r["repo_name"], "url": r["repo_url"], "project": _text(r["project_name"]),
            "battlefield": _text(r["battlefield"]), "owner": _text(r["owner"]),
            "description": _text(r["description"]), "published_at": r["published_at"],
            "days_since_publish": days, "stale": stale, "n_models": int(_num(r["n_models"]) or 0),
            "has_readme": _flag(r["has_readme"]), "health": _num(r["doc_health_score"]),
            "status": _project_status([m["status"] for m in own]), "alerts": alerts,
        })
    out_repos.sort(key=lambda x: (x["project"] or x["repo"]).lower())
    out_models.sort(key=lambda x: (x["repo"], x["id"].lower()))
    return {"repos": out_repos, "models": out_models, "stale_days": stale_days}


def query(sql: str) -> list[dict]:
    """Ejecuta una consulta en el warehouse de la App y devuelve las filas como diccionarios.

    Usa la identidad de la App (``DATABRICKS_CLIENT_ID``/``SECRET`` inyectados por Databricks Apps,
    o el perfil del CLI en local) y el catálogo y schema de ``KC_CATALOG`` y ``KC_SCHEMA``.

    :param sql: Consulta sin parámetros de usuario.
    :returns: Una lista de filas; los valores llegan como texto o ``None``.
    :raises RuntimeError: Si la consulta termina en un estado distinto de ``SUCCEEDED``.
    """
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import StatementState

    w = WorkspaceClient()
    api = w.statement_execution
    res = api.execute_statement(
        statement=sql, warehouse_id=os.environ["DATABRICKS_WAREHOUSE_ID"],
        catalog=os.environ["KC_CATALOG"], schema=os.environ["KC_SCHEMA"], wait_timeout="30s")
    # Un warehouse detenido tarda en arrancar: se sigue esperando más allá del wait_timeout.
    while res.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(2)
        res = api.get_statement(res.statement_id)
    if res.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(f"Consulta {res.status.state.value}: {res.status.error and res.status.error.message}")
    cols = [c.name for c in res.manifest.schema.columns]
    rows, chunk = list(res.result.data_array or []), res.result
    while chunk.next_chunk_index is not None:
        chunk = api.get_statement_result_chunk_n(res.statement_id, chunk.next_chunk_index)
        rows += chunk.data_array or []
    return [dict(zip(cols, row)) for row in rows]


def load_catalog(now: datetime) -> dict:
    """Lee ``kc_repos`` y ``kc_models`` y arma el catálogo (``KC_STALE_DAYS``, 90 por defecto).

    :param now: Instante de referencia, con zona horaria.
    """
    stale_days = int(os.environ.get("KC_STALE_DAYS", "90"))
    return build_catalog(query(REPOS_SQL), query(MODELS_SQL), now, stale_days)
