"""Capa de datos de la App: lee el índice (``data/index.json``) y arma las respuestas de la API.

El índice lo genera ``kc_indexer.build`` y viaja dentro de la App en cada despliegue. Se carga una
sola vez, al primer uso, y todo se responde desde memoria. Las funciones ``build_*`` son puras.
"""

import json
import os
from datetime import datetime
from functools import cache
from pathlib import Path

INDEX_PATH = Path(__file__).resolve().parent.parent / "data" / "index.json"
MAX_HITS = 200

SNIPPET = 80  # caracteres a cada lado de la primera aparición
STATUS_ORDER = ("produccion", "desarrollo", "retirado")
# Campos del contrato que el indexador guarda en extra_json porque no tienen columna propia.
CARD_FIELDS = ("target", "frequency", "trained_at", "mlflow")


def _num(value):
    """Convierte un valor numérico (o su texto) en ``float``, o ``None`` si está vacío."""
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

    :param repos: Filas de ``kc_repos`` (como las escribe el indexador).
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

    :param rows: Filas de aristas del índice.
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


@cache
def index() -> dict:
    """El índice completo, leído una vez de ``KC_INDEX`` (por defecto ``app/data/index.json``).

    :raises FileNotFoundError: Si la App se desplegó sin armar el índice.
    """
    return json.loads(Path(os.environ.get("KC_INDEX", INDEX_PATH)).read_text(encoding="utf-8"))


def load_catalog(now: datetime) -> dict:
    """Repos y modelos del índice (``KC_STALE_DAYS``, 90 por defecto), con su fecha de armado.

    :param now: Instante de referencia, con zona horaria.
    """
    idx = index()
    stale_days = int(os.environ.get("KC_STALE_DAYS", "90"))
    return {**build_catalog(idx["repos"], idx["models"], now, stale_days), "generated_at": idx["generated_at"]}


def load_lineage() -> list[dict]:
    """Todas las aristas de linaje del índice."""
    return build_lineage(index()["edges"])


def load_docs(repo: str) -> list[dict]:
    """Documentos publicados de un repo, sin contenido, ordenados por ruta.

    :param repo: Nombre del repo.
    """
    rows = sorted((d for d in index()["docs"] if d["repo_name"] == repo), key=lambda d: d["path"])
    return [{"path": d["path"], "model": _text(d["model_id"]), "type": d["doc_type"], "size": d["size_bytes"]} for d in rows]


def load_doc(repo: str, path: str) -> dict | None:
    """Contenido de un documento, o ``None`` si no está en el índice.

    :param repo: Nombre del repo.
    :param path: Ruta del documento dentro del repo, por ejemplo ``docs/m1/technical/index.md``.
    """
    for d in index()["docs"]:
        if d["repo_name"] == repo and d["path"] == path:
            return {"path": path, "content": d["content"], "sha": d["content_sha"]}
    return None


def search_docs(q: str) -> list[dict]:
    """Busca ``q`` (sin distinguir mayúsculas) en el contenido y la ruta de todos los documentos.

    :param q: Texto a buscar, ya validado (al menos 3 caracteres).
    """
    needle = q.lower()
    rows = [d for d in index()["docs"] if needle in d["content"].lower() or needle in d["path"].lower()]
    return build_hits(rows, q)[:MAX_HITS]
