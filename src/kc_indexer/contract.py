"""Reglas del contrato de documentación ``kc_schema: 1``.

Funciones puras: reciben texto y devuelven datos normalizados más una lista de alertas.
Nunca lanzan excepciones por documentación mal formada; la tolerancia es parte del contrato.
"""

from __future__ import annotations

import json
import re

import yaml

BATTLEFIELDS = ("an_bminor", "an_bmayor", "an_riesgo", "an_tesore", "an_coaam")
STATUSES = ("desarrollo", "produccion", "retirado")
PHASES = ("build_universe", "make_dataset", "make_features", "process_model")
REQUIRED = ("project", "battlefield", "model_name", "status")
KNOWN_KEYS = {
    "kc_schema",
    "project",
    "battlefield",
    "model_name",
    "description",
    "status",
    "version",
    "model_type",
    "algorithm",
    "framework",
    "target",
    "frequency",
    "owner",
    "features",
    "metrics",
    "trained_at",
    "mlflow",
}

_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)
_MERMAID = re.compile(r"```mermaid\s*\n(.*?)```", re.S)
_NODE = re.compile(
    r"^\s*([A-Za-z_][\w-]*)\s*"  # id del nodo
    r'(?:\[\(\s*"?([^"\])]+)"?\s*\)\]'  # [("tabla")]  cilindro
    r'|\[\s*"?([^"\]]+)"?\s*\]'  # [texto]
    r'|\{\{\s*"?([^"}]+)"?\s*\}\})?\s*$'  # {{texto}}
)
_BACKTICK = re.compile(r"`([^`]+)`")
_MD_LINK = re.compile(r"\]\(([^)#\s]+\.md)(?:#[^)]*)?\)")


def is_fqn(table: str) -> bool:
    """Indica si ``table`` tiene la forma ``catalogo.schema.tabla``.

    :param table: Nombre de tabla tal como aparece en el linaje.
    :returns: ``True`` si tiene exactamente tres partes no vacías.
    """
    parts = table.split(".")
    return len(parts) == 3 and all(parts)


def parse_metadata(text: str) -> dict:
    """Lee y valida ``metadata_model.json``.

    :param text: Contenido del archivo.
    :returns: ``{"ok", "fields", "extra", "alerts"}``. ``ok`` es ``False`` solo si el JSON es
        ilegible; en ese caso ``fields`` y ``extra`` vienen vacíos.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return {
            "ok": False,
            "fields": {},
            "extra": {},
            "alerts": [f"metadata_model.json inválido (línea {exc.lineno}): {exc.msg}."],
        }
    if not isinstance(data, dict):
        return {"ok": False, "fields": {}, "extra": {}, "alerts": ["metadata_model.json no es un objeto JSON."]}

    fields = {k: v for k, v in data.items() if k in KNOWN_KEYS}
    extra = {k: v for k, v in data.items() if k not in KNOWN_KEYS}
    alerts = [f"Falta el campo obligatorio «{k}»." for k in REQUIRED if not fields.get(k)]
    bf, st = fields.get("battlefield"), fields.get("status")
    if bf and bf not in BATTLEFIELDS:
        alerts.append(f"Battlefield «{bf}» fuera del catálogo ({' | '.join(BATTLEFIELDS)}).")
    if st and st not in STATUSES:
        alerts.append(f"Estado «{st}» fuera del catálogo ({' | '.join(STATUSES)}).")
    metrics = fields.get("metrics")
    if metrics is not None and not isinstance(metrics, dict):
        alerts.append("«metrics» debe ser un objeto {nombre: número}.")
    elif metrics:
        bad = [k for k, v in metrics.items() if isinstance(v, bool) or not isinstance(v, (int, float))]
        if bad:
            alerts.append("Métricas que no son números: " + ", ".join(sorted(bad)) + ".")
    elif metrics is None or metrics == {}:
        alerts.append("No declara métricas.")
    return {"ok": True, "fields": fields, "extra": extra, "alerts": alerts}


def parse_lineage(text: str) -> dict:
    """Extrae las aristas de linaje de ``lineage/lineage.md``.

    Usa el front matter ``steps`` si existe (``declarado``). Si no, infiere del Mermaid y, en
    último caso, de las secciones ``## <fase>`` (``inferido``).

    :param text: Contenido del archivo.
    :returns: ``{"confidence", "edges", "alerts"}``; cada arista es
        ``{"phase", "src", "dst", "is_final"}``. ``dst`` puede ser ``None`` si la salida no
        está documentada.
    """
    fm = _FRONT_MATTER.match(text)
    if fm:
        try:
            meta = yaml.safe_load(fm.group(1)) or {}
        except yaml.YAMLError:
            meta = {}
        if isinstance(meta, dict) and isinstance(meta.get("steps"), list):
            return _from_steps(meta["steps"])
    phases = _infer_from_mermaid(text) or _infer_from_sections(text)
    result = _from_phase_map(phases)
    if result["edges"]:
        result["alerts"].insert(0, "Linaje inferido del markdown: no tiene front matter kc_schema (menor confianza).")
    else:
        result["alerts"] = ["No se pudo extraer ninguna tabla del linaje."]
    return result


def _from_steps(steps: list) -> dict:
    edges, alerts, seen = [], [], []
    for step in steps:
        if not isinstance(step, dict):
            alerts.append("Paso de linaje mal formado (no es un objeto).")
            continue
        phase, out = str(step.get("phase", "")), step.get("output")
        out = str(out) if out else None
        seen.append(phase)
        if phase not in PHASES:
            alerts.append(f"Fase «{phase}» fuera de las canónicas.")
        for src in step.get("inputs") or []:
            edges.append({"phase": phase, "src": str(src), "dst": out, "is_final": phase == "process_model" and out is not None})
    return {"confidence": "declarado", "edges": edges, "alerts": alerts + _shape_alerts(edges, seen)}


def _infer_from_mermaid(text: str) -> dict:
    """Devuelve ``{fase: {"inputs": [...], "output": tabla|None}}`` a partir del Mermaid."""
    phases: dict = {}
    for block in _MERMAID.findall(text):
        labels, raw = {}, []
        for line in block.splitlines():
            if "-->" not in line:
                m = _NODE.match(line)
                label = next((g for g in m.groups()[1:] if g), None) if m else None
                if label:
                    labels[m.group(1)] = label.strip()
                continue
            parts = re.split(r"-->\s*(?:\|([^|]*)\|)?", line)
            nodes = [p for i, p in enumerate(parts) if i % 2 == 0]
            tags = [p for i, p in enumerate(parts) if i % 2 == 1]
            ids = []
            for chunk in nodes:
                group = []
                for piece in chunk.split("&"):
                    m = _NODE.match(piece)
                    if not m:
                        continue
                    nid, label = m.group(1), next((g for g in m.groups()[1:] if g), None)
                    if label:
                        labels[nid] = label.strip()
                    group.append(nid)
                ids.append(group)
            for i in range(len(ids) - 1):
                for a in ids[i]:
                    for b in ids[i + 1]:
                        raw.append((a, b, (tags[i] or "").strip() if i < len(tags) else ""))
        for a, b, tag in raw:
            la, lb = labels.get(a, a), labels.get(b, b)
            if tag in PHASES:  # tabla -->|fase| tabla
                phases.setdefault(tag, {"inputs": [], "output": None})
                phases[tag]["inputs"].append(la)
                phases[tag]["output"] = lb
            elif lb in PHASES and la not in PHASES:  # tabla --> fase
                phases.setdefault(lb, {"inputs": [], "output": None})["inputs"].append(la)
            elif la in PHASES and lb not in PHASES:  # fase --> tabla
                phases.setdefault(la, {"inputs": [], "output": None})["output"] = lb
            elif la in PHASES and lb in PHASES:
                phases.setdefault(la, {"inputs": [], "output": None})
                phases.setdefault(lb, {"inputs": [], "output": None})
    return phases


def _infer_from_sections(text: str) -> dict:
    phases, current, final = {}, None, None
    for line in text.splitlines():
        if line.startswith("## "):
            title = line[3:].strip()
            current = title if title in PHASES else ("__out__" if "salida" in title.lower() else None)
            if current in PHASES:
                phases.setdefault(current, {"inputs": [], "output": None})
            continue
        for name in _BACKTICK.findall(line):
            if current in PHASES:
                phases[current]["inputs"].append(name)
            elif current == "__out__":
                final = name
    if final:
        phases.setdefault("process_model", {"inputs": [], "output": None})["output"] = final
    return phases


def _from_phase_map(phases: dict) -> dict:
    ordered = [p for p in PHASES if p in phases] + [p for p in phases if p not in PHASES]
    outs = [phases[p]["output"] for p in ordered if phases[p]["output"]]
    final = outs[-1] if outs else None
    edges = []
    for p in ordered:
        dst = phases[p]["output"] or final
        for src in dict.fromkeys(phases[p]["inputs"]):
            edges.append({"phase": p, "src": src, "dst": dst, "is_final": dst is not None and dst == final})
    alerts = _shape_alerts(edges, ordered)
    return {"confidence": "inferido", "edges": edges, "alerts": alerts}


def _shape_alerts(edges: list, phases_seen: list) -> list:
    alerts = []
    missing = [p for p in PHASES if p not in phases_seen]
    if missing:
        alerts.append("Faltan fases en el linaje: " + ", ".join(missing) + ".")
    if not any(e["is_final"] for e in edges):
        alerts.append("El linaje no declara la tabla de salida de process_model.")
    bad = sorted({t for e in edges for t in (e["src"], e["dst"]) if t and not is_fqn(t)})
    if bad:
        alerts.append("Tablas sin nombre completo catalogo.schema.tabla: " + ", ".join(bad) + ".")
    return alerts


def technical_status(files: dict[str, str]) -> tuple[str, list[str]]:
    """Evalúa la documentación técnica de un modelo.

    :param files: ``{nombre_archivo: contenido}`` de ``technical/*.md``.
    :returns: ``(estado, alertas)`` con estado ``completa``, ``incompleta`` o ``ausente``.
    """
    if not files:
        return "ausente", ["No tiene documentación técnica."]
    broken = sorted(
        {
            link
            for text in files.values()
            for link in _MD_LINK.findall(text)
            if "://" not in link and link.split("/")[-1] not in files
        }
    )
    if broken:
        return "incompleta", ["Documentación técnica incompleta: enlaza archivos no publicados (" + ", ".join(broken) + ")."]
    return "completa", []


def model_health(card_ok: bool, has_lineage: bool, tech: str) -> int:
    """Puntaje de salud de documentación de un modelo (0-100).

    :param card_ok: La ficha ``metadata_model.json`` es legible.
    :param has_lineage: Se extrajo al menos una arista de linaje.
    :param tech: Estado de la documentación técnica.
    :returns: 45 por ficha + 35 por linaje + 20 por doc técnica completa (10 si incompleta).
    """
    return (45 if card_ok else 0) + (35 if has_lineage else 0) + {"completa": 20, "incompleta": 10}.get(tech, 0)
