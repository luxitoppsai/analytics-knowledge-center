"""Convierte la documentación de un repo en los registros del índice.

La entrada es una carpeta con ``README.md`` y ``docs/**`` (el clon parcial del repo) más su
manifest. Todo aquí es determinista: misma entrada y mismo ``now`` dan los mismos registros.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from kc_indexer.contract import BATTLEFIELDS, model_health, parse_lineage, parse_metadata, technical_status


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _doc_row(repo: str, root: Path, path: Path, model_id: str | None, doc_type: str, now: datetime) -> dict:
    raw = path.read_bytes()
    return {
        "repo_name": repo,
        "path": path.relative_to(root).as_posix(),
        "model_id": model_id,
        "doc_type": doc_type,
        "content": raw.decode("utf-8", errors="replace"),
        "content_sha": hashlib.sha256(raw).hexdigest(),
        "size_bytes": len(raw),
        "indexed_at": now,
    }


def _is_model_dir(d: Path) -> bool:
    return d.is_dir() and any((d / n).exists() for n in ("metadata_model.json", "lineage", "technical"))


def _majority(values: list) -> tuple[str | None, bool]:
    """Valor más frecuente y si hubo discrepancia entre valores no vacíos."""
    vals = [v for v in values if v]
    if not vals:
        return None, False
    counts = Counter(vals).most_common()
    return counts[0][0], len(counts) > 1


def _readme_summary(text: str) -> str | None:
    para = []
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            if para:
                break
            continue
        para.append(line.strip())
    return " ".join(para) or None


def build_records(snapshot: Path, manifest: dict, now: datetime) -> dict[str, list[dict]]:
    """Construye los registros de repos, modelos, documentos y aristas de linaje de un repo.

    :param snapshot: Carpeta con ``docs/`` y opcionalmente ``README.md``.
    :param manifest: Datos del repo (``repo``, ``sha``, ``url``, ``published_at``, ...), ver
        :func:`kc_indexer.build.fetch`.
    :param now: Marca de tiempo de indexado, inyectada para que el resultado sea reproducible.
    :returns: ``{"repos": [...], "models": [...], "docs": [...], "edges": [...]}``.
    """
    repo = manifest["repo"]
    docs_dir = snapshot / "docs"
    readme = snapshot / "README.md"
    repo_alerts, models, docs, edges = [], [], [], []

    if readme.is_file():
        docs.append(_doc_row(repo, snapshot, readme, None, "readme", now))
    else:
        repo_alerts.append("El repo no tiene README.")

    entries = sorted(docs_dir.iterdir()) if docs_dir.is_dir() else []
    ignored = [e.name + ("/" if e.is_dir() else "") for e in entries if not _is_model_dir(e)]
    if ignored:
        repo_alerts.append("Ignorados en docs/ (no son modelos): " + ", ".join(ignored) + ".")
    if not docs_dir.is_dir():
        repo_alerts.append("El repo no tiene carpeta docs/.")

    for d in (e for e in entries if _is_model_dir(e)):
        mid, alerts = d.name, []
        meta_path = d / "metadata_model.json"
        if meta_path.is_file():
            meta = parse_metadata(_read(meta_path))
            docs.append(_doc_row(repo, snapshot, meta_path, mid, "metadata", now))
        else:
            meta = {"ok": False, "fields": {}, "extra": {}, "alerts": ["No tiene metadata_model.json."]}
        alerts += meta["alerts"]

        lin_files = sorted((d / "lineage").glob("*.md")) if (d / "lineage").is_dir() else []
        lin = {"confidence": None, "edges": [], "alerts": ["No tiene linaje publicado."]}
        if lin_files:
            main = next((f for f in lin_files if f.name == "lineage.md"), lin_files[0])
            if len(lin_files) > 1:
                alerts.append(f"lineage/ tiene {len(lin_files)} archivos; se usa {main.name}.")
            lin = parse_lineage(_read(main))
            for f in lin_files:
                docs.append(_doc_row(repo, snapshot, f, mid, "lineage", now))
        alerts += lin["alerts"]

        tech_files = sorted((d / "technical").glob("*.md")) if (d / "technical").is_dir() else []
        tech_state, tech_alerts = technical_status({f.name: _read(f) for f in tech_files})
        alerts += tech_alerts
        docs += [_doc_row(repo, snapshot, f, mid, "technical", now) for f in tech_files]

        f = meta["fields"]
        has_lineage = bool(lin["edges"])
        models.append(
            {
                "repo_name": repo,
                "model_id": mid,
                "model_name": f.get("model_name"),
                "project": f.get("project"),
                "battlefield": f.get("battlefield"),
                "status": f.get("status"),
                "version": None if f.get("version") is None else str(f.get("version")),
                "model_type": f.get("model_type"),
                "algorithm": f.get("algorithm"),
                "framework": f.get("framework"),
                "owner": f.get("owner"),
                "description": f.get("description"),
                "metrics_json": _dumps(f.get("metrics") or {}),
                "features_json": _dumps(f.get("features") or []),
                "extra_json": _dumps(
                    {k: v for k, v in f.items() if k in ("target", "frequency", "trained_at", "mlflow", "kc_schema")}
                    | meta["extra"]
                ),
                "has_model_card": meta["ok"],
                "has_lineage": has_lineage,
                "lineage_source": lin["confidence"] if has_lineage else None,
                "tech_status": tech_state,
                "health": float(model_health(meta["ok"], has_lineage, tech_state)),
                "alerts_json": _dumps(alerts),
                "indexed_at": now,
            }
        )
        unique = {(e["phase"], e["src"], e["dst"]): e for e in lin["edges"]}  # sin aristas duplicadas
        edges += [
            {
                "repo_name": repo,
                "model_id": mid,
                "phase": e["phase"],
                "src_table": e["src"],
                "dst_table": e["dst"],
                "is_final_output": e["is_final"],
                "confidence": lin["confidence"],
                "indexed_at": now,
            }
            for e in unique.values()
        ]

    project, c1 = _majority([m["project"] for m in models])
    battlefield, c2 = _majority(
        [m["battlefield"] for m in models if m["battlefield"] in BATTLEFIELDS]
    )  # solo valores del catálogo
    owner, c3 = _majority([m["owner"] for m in models])
    for name, conflict in (("project", c1), ("battlefield", c2), ("owner", c3)):
        if conflict:
            repo_alerts.append(f"Los modelos no coinciden en «{name}»: se usa el valor mayoritario.")
    if not models:
        repo_alerts.append("No se encontró ningún modelo en docs/.")
    has_readme = readme.is_file()
    avg = sum(m["health"] for m in models) / len(models) if models else 0.0
    repo_row = {
        "repo_name": repo,
        "repo_url": manifest.get("url"),
        "project_name": project or repo,
        "battlefield": battlefield,
        "owner": owner,
        "description": manifest.get("description") or (_readme_summary(_read(readme)) if has_readme else None),
        "topics": list(manifest.get("topics") or []),
        "last_sha": manifest.get("sha"),
        "published_at": datetime.fromisoformat(manifest["published_at"].replace("Z", "+00:00"))
        if manifest.get("published_at")
        else None,
        "indexed_at": now,
        "n_models": len(models),
        "has_readme": has_readme,
        "doc_health_score": round((25 if has_readme else 0) + 0.75 * avg, 1),
        "alerts_json": _dumps(repo_alerts),
    }
    return {"repos": [repo_row], "models": models, "docs": docs, "edges": edges}
