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
       algorithm, framework, owner, description, metrics_json, features_json, extra_json,
       has_model_card, has_lineage, lineage_source, tech_status, health, alerts_json
FROM kc_models
"""
EDGES_SQL = """
SELECT repo_name, model_id, phase, src_table, dst_table, is_final_output, confidence
FROM kc_lineage_edges
"""
DOCS_SQL = """
SELECT path, model_id, doc_type, size_bytes FROM kc_docs WHERE repo_name = :repo ORDER BY path
"""
DOC_SQL = "SELECT content, content_sha FROM kc_docs WHERE repo_name = :repo AND path = :path"
SEARCH_SQL = """
SELECT repo_name, path, model_id, doc_type, content FROM kc_docs
WHERE instr(lower(content), lower(:q)) > 0 OR instr(lower(path), lower(:q)) > 0
LIMIT 200
"""
SNIPPET = 80  # caracteres a cada lado de la primera aparición
STATUS_ORDER = ("produccion", "desarrollo", "retirado")
# Campos del contrato que el indexador guarda en extra_json porque no tienen columna propia.
CARD_FIELDS = ("target", "frequency", "trained_at", "mlflow")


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
    """Estado del proyecto: el más avanzado de sus modelos (producción > desarrollo > retirado)."""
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
        extra = json.loads(m["extra_json"] or "{}")
        model = {
            "repo": m["repo_name"],
            "id": m["model_id"],
            "name": _text(m["model_name"]),
            "project": _text(m["project"]),
            "battlefield": _text(m["battlefield"]),
            "status": _text(m["status"]),
            "version": _text(m["version"]),
            "type": _text(m["model_type"]),
            "algorithm": _text(m["algorithm"]),
            "framework": _text(m["framework"]),
            "owner": _text(m["owner"]),
            "description": _text(m["description"]),
            "metrics": json.loads(m["metrics_json"] or "{}"),
            "features": json.loads(m["features_json"] or "[]"),
            "fields": {k: extra[k] for k in CARD_FIELDS if k in extra},
            "other_fields": {k: v for k, v in extra.items() if k not in CARD_FIELDS and k != "kc_schema"},
            "has_model_card": _flag(m["has_model_card"]),
            "has_lineage": _flag(m["has_lineage"]),
            "lineage_source": _text(m["lineage_source"]),
            "tech_status": m["tech_status"],
            "health": _num(m["health"]),
            "alerts": json.loads(m["alerts_json"] or "[]"),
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
        alerts += [f"{m['id']}: {len(m['alerts'])} alerta{'s' if len(m['alerts']) != 1 else ''}." for m in own if m["alerts"]]
        out_repos.append(
            {
                "repo": r["repo_name"],
                "url": r["repo_url"],
                "project": _text(r["project_name"]),
                "battlefield": _text(r["battlefield"]),
                "owner": _text(r["owner"]),
                "description": _text(r["description"]),
                "published_at": r["published_at"],
                "days_since_publish": days,
                "stale": stale,
                "n_models": int(_num(r["n_models"]) or 0),
                "has_readme": _flag(r["has_readme"]),
                "health": _num(r["doc_health_score"]),
                "status": _project_status([m["status"] for m in own]),
                "alerts": alerts,
            }
        )
    out_repos.sort(key=lambda x: (x["project"] or x["repo"]).lower())
    out_models.sort(key=lambda x: (x["repo"], x["id"].lower()))
    return {"repos": out_repos, "models": out_models, "stale_days": stale_days}


def build_lineage(rows: list[dict]) -> list[dict]:
    """Normaliza las filas de ``kc_lineage_edges`` para el grafo.

    :param rows: Filas tal como llegan del warehouse.
    :returns: Aristas ``{repo, model, phase, src, dst, final, confidence}``; ``dst`` es ``None``
        cuando el linaje no declara la tabla que produce la fase.
    """
    return [
        {
            "repo": r["repo_name"],
            "model": r["model_id"],
            "phase": r["phase"],
            "src": r["src_table"],
            "dst": _text(r["dst_table"]),
            "final": _flag(r["is_final_output"]),
            "confidence": r["confidence"],
        }
        for r in rows
    ]


def build_hits(rows: list[dict], q: str) -> list[dict]:
    """Arma los resultados de la búsqueda: apariciones y un fragmento alrededor de la primera.

    :param rows: Filas de ``kc_docs`` con ``content``.
    :param q: Texto buscado (sin distinguir mayúsculas).
    :returns: ``{repo, path, model, type, count, snippet}`` ordenados por apariciones (más primero).
    """
    needle = q.lower()
    hits = []
    for r in rows:
        text = r["content"] or ""
        low = text.lower()
        first = low.find(needle)
        count = low.count(needle) + r["path"].lower().count(needle)
        if first < 0:
            snippet = " ".join(text[: 2 * SNIPPET].split())
        else:
            start, end = max(0, first - SNIPPET), first + len(q) + SNIPPET
            snippet = ("… " if start else "") + " ".join(text[start:end].split()) + (" …" if end < len(text) else "")
        hits.append(
            {
                "repo": r["repo_name"],
                "path": r["path"],
                "model": _text(r["model_id"]),
                "type": r["doc_type"],
                "count": count,
                "snippet": snippet,
            }
        )
    hits.sort(key=lambda h: (-h["count"], h["repo"], h["path"]))
    return hits


def query(sql: str, **params: str) -> list[dict]:
    """Ejecuta una consulta en el warehouse de la App y devuelve las filas como diccionarios.

    Usa la identidad de la App (``DATABRICKS_CLIENT_ID``/``SECRET`` inyectados por Databricks Apps,
    o el perfil del CLI en local) y el catálogo y schema de ``KC_CATALOG`` y ``KC_SCHEMA``.

    :param sql: Consulta; los valores de usuario van como ``:nombre`` y se pasan en ``params``.
    :param params: Valores de los parámetros con nombre, siempre como texto.
    :returns: Una lista de filas; los valores llegan como texto o ``None``.
    :raises RuntimeError: Si la consulta termina en un estado distinto de ``SUCCEEDED``.
    """
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import StatementParameterListItem, StatementState

    w = WorkspaceClient()
    api = w.statement_execution
    res = api.execute_statement(
        statement=sql,
        warehouse_id=os.environ["DATABRICKS_WAREHOUSE_ID"],
        catalog=os.environ["KC_CATALOG"],
        schema=os.environ["KC_SCHEMA"],
        wait_timeout="30s",
        parameters=[StatementParameterListItem(name=k, value=v) for k, v in params.items()] or None,
    )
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
    return [dict(zip(cols, row, strict=True)) for row in rows]


def load_catalog(now: datetime) -> dict:
    """Lee ``kc_repos`` y ``kc_models`` y arma el catálogo (``KC_STALE_DAYS``, 90 por defecto).

    :param now: Instante de referencia, con zona horaria.
    """
    stale_days = int(os.environ.get("KC_STALE_DAYS", "90"))
    return build_catalog(query(REPOS_SQL), query(MODELS_SQL), now, stale_days)


def load_lineage() -> list[dict]:
    """Todas las aristas de linaje del índice."""
    return build_lineage(query(EDGES_SQL))


def load_docs(repo: str) -> list[dict]:
    """Documentos publicados de un repo, sin contenido.

    :param repo: Nombre del repo.
    """
    return [
        {"path": d["path"], "model": _text(d["model_id"]), "type": d["doc_type"], "size": int(_num(d["size_bytes"]) or 0)}
        for d in query(DOCS_SQL, repo=repo)
    ]


def load_doc(repo: str, path: str) -> dict | None:
    """Contenido de un documento, o ``None`` si no está en el índice.

    :param repo: Nombre del repo.
    :param path: Ruta del documento dentro del repo, por ejemplo ``docs/m1/technical/index.md``.
    """
    rows = query(DOC_SQL, repo=repo, path=path)
    return {"path": path, "content": rows[0]["content"], "sha": rows[0]["content_sha"]} if rows else None


def search_docs(q: str) -> list[dict]:
    """Busca ``q`` en el contenido y la ruta de todos los documentos publicados.

    :param q: Texto a buscar, ya validado (al menos 3 caracteres).
    """
    return build_hits(query(SEARCH_SQL, q=q), q)
