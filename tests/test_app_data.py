"""Pruebas del armado del catálogo de la App con filas como las devuelve el warehouse (texto)."""
import json
from datetime import datetime, timezone

from kc_app.data import build_catalog

NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)


def repo(name, published_at="2026-11-29T20:00:00.000Z", alerts=(), **kw):
    row = {"repo_name": name, "repo_url": f"https://github.com/x/{name}", "project_name": "Proyecto " + name,
           "battlefield": "an_bminor", "owner": "equipo", "description": "Desc", "published_at": published_at,
           "n_models": "2", "has_readme": "true", "doc_health_score": "91.6", "alerts_json": json.dumps(list(alerts))}
    return {**row, **kw}


def model(repo_name, model_id, status="produccion", alerts=(), **kw):
    row = {"repo_name": repo_name, "model_id": model_id, "model_name": "Nombre", "project": "P", "battlefield": "an_bminor",
           "status": status, "version": "1.0.0", "model_type": "clasificacion", "algorithm": "", "framework": None,
           "owner": "equipo", "metrics_json": '{"auc": 0.87}', "has_model_card": "true", "has_lineage": "false",
           "lineage_source": None, "tech_status": "ausente", "health": "80.0", "alerts_json": json.dumps(list(alerts))}
    return {**row, **kw}


def test_tipos_y_vacios():
    cat = build_catalog([repo("coaa-a")], [model("coaa-a", "m1")], NOW, 90)
    r, m = cat["repos"][0], cat["models"][0]
    assert r["n_models"] == 2 and r["health"] == 91.6 and r["has_readme"] is True and r["days_since_publish"] == 0
    assert m["metrics"] == {"auc": 0.87} and m["health"] == 80.0 and m["has_lineage"] is False
    assert m["algorithm"] is None and m["framework"] is None  # "" y NULL se ven igual en la UI
    assert cat["stale_days"] == 90


def test_estado_del_proyecto_es_el_mas_avanzado():
    models = [model("coaa-a", "m1", "desarrollo"), model("coaa-a", "m2", "produccion"),
              model("coaa-b", "m3", "piloto"), model("coaa-b", "m4", None)]
    repos = {r["repo"]: r for r in build_catalog([repo("coaa-a"), repo("coaa-b")], models, NOW, 90)["repos"]}
    assert repos["coaa-a"]["status"] == "produccion"
    assert repos["coaa-b"]["status"] is None  # "piloto" está fuera del catálogo


def test_desactualizado_y_alertas_de_modelos():
    rows = [repo("coaa-viejo", published_at="2026-07-01T00:00:00.000Z", alerts=["El repo no tiene README."])]
    models = [model("coaa-viejo", "m1", alerts=["a", "b"]), model("coaa-viejo", "m2", alerts=["c"]), model("coaa-viejo", "m3")]
    r = build_catalog(rows, models, NOW, 90)["repos"][0]
    assert r["stale"] is True and r["days_since_publish"] == 152
    assert r["alerts"] == ["El repo no tiene README.", "Sin publicar hace más de 90 días.", "m1: 2 alertas.", "m2: 1 alerta."]


def test_repo_sin_modelos_ni_fecha():
    r = build_catalog([repo("coaa-x", published_at=None, n_models="0")], [], NOW, 90)["repos"][0]
    assert r["status"] is None and r["stale"] is False and r["days_since_publish"] is None and r["n_models"] == 0
