"""Pruebas del armado del catálogo de la App con filas como las devuelve el warehouse (texto)."""

import json
from datetime import UTC, datetime

from kc_app.data import build_catalog, build_hits, build_lineage

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


def repo(name, published_at="2026-11-29T20:00:00.000Z", alerts=(), **kw):
    row = {
        "repo_name": name,
        "repo_url": f"https://github.com/x/{name}",
        "project_name": "Proyecto " + name,
        "battlefield": "an_bminor",
        "owner": "equipo",
        "description": "Desc",
        "published_at": published_at,
        "n_models": "2",
        "has_readme": "true",
        "doc_health_score": "91.6",
        "alerts_json": json.dumps(list(alerts)),
    }
    return {**row, **kw}


def model(repo_name, model_id, status="produccion", alerts=(), **kw):
    row = {
        "repo_name": repo_name,
        "model_id": model_id,
        "model_name": "Nombre",
        "project": "P",
        "battlefield": "an_bminor",
        "status": status,
        "version": "1.0.0",
        "model_type": "clasificacion",
        "algorithm": "",
        "framework": None,
        "owner": "equipo",
        "description": "",
        "metrics_json": '{"auc": 0.87}',
        "features_json": None,
        "extra_json": None,
        "has_model_card": "true",
        "has_lineage": "false",
        "lineage_source": None,
        "tech_status": "ausente",
        "health": "80.0",
        "alerts_json": json.dumps(list(alerts)),
    }
    return {**row, **kw}


def test_tipos_y_vacios():
    cat = build_catalog([repo("coaa-a")], [model("coaa-a", "m1")], NOW, 90)
    r, m = cat["repos"][0], cat["models"][0]
    assert r["n_models"] == 2 and r["health"] == 91.6 and r["has_readme"] is True and r["days_since_publish"] == 0
    assert m["metrics"] == {"auc": 0.87} and m["health"] == 80.0 and m["has_lineage"] is False
    assert m["algorithm"] is None and m["framework"] is None  # "" y NULL se ven igual en la UI
    assert cat["stale_days"] == 90


def test_estado_del_proyecto_es_el_mas_avanzado():
    models = [
        model("coaa-a", "m1", "desarrollo"),
        model("coaa-a", "m2", "produccion"),
        model("coaa-b", "m3", "piloto"),
        model("coaa-b", "m4", None),
    ]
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


def test_campos_de_la_ficha_y_fuera_del_contrato():
    extra = {"kc_schema": 1, "target": "flg", "mlflow": {"version": "7"}, "sponsor": "Gerencia"}
    m = build_catalog([], [model("coaa-a", "m1", extra_json=json.dumps(extra), features_json='["f1"]')], NOW, 90)["models"][0]
    assert m["fields"] == {"target": "flg", "mlflow": {"version": "7"}}
    assert m["other_fields"] == {"sponsor": "Gerencia"}  # kc_schema no se muestra
    assert m["features"] == ["f1"] and m["description"] is None


def test_aristas_sin_salida_declarada():
    rows = [
        {
            "repo_name": "r",
            "model_id": "m",
            "phase": "make_dataset",
            "src_table": "a.b.c",
            "dst_table": None,
            "is_final_output": "false",
            "confidence": "inferido",
        },
        {
            "repo_name": "r",
            "model_id": "m",
            "phase": "process_model",
            "src_table": "a.b.f",
            "dst_table": "a.b.out",
            "is_final_output": "true",
            "confidence": "declarado",
        },
    ]
    e = build_lineage(rows)
    assert e[0]["dst"] is None and e[0]["final"] is False
    assert e[1] == {
        "repo": "r",
        "model": "m",
        "phase": "process_model",
        "src": "a.b.f",
        "dst": "a.b.out",
        "final": True,
        "confidence": "declarado",
    }


def test_busqueda_cuenta_apariciones_y_arma_el_fragmento():
    largo = "x " * 100 + "usa la tabla HM_TRX_MENSUAL y otra vez hm_trx_mensual" + " y" * 100
    rows = [
        {"repo_name": "r", "path": "docs/m/lineage/lineage.md", "model_id": "m", "doc_type": "lineage", "content": largo},
        {"repo_name": "r", "path": "README.md", "model_id": None, "doc_type": "readme", "content": "una vez hm_trx_mensual"},
    ]
    hits = build_hits(rows, "hm_trx_mensual")
    assert [h["count"] for h in hits] == [2, 1]  # más apariciones primero
    assert hits[0]["snippet"].startswith("… ") and hits[0]["snippet"].endswith(" …")
    assert "HM_TRX_MENSUAL" in hits[0]["snippet"] and len(hits[0]["snippet"]) < 200
    assert hits[1] == {
        "repo": "r",
        "path": "README.md",
        "model": None,
        "type": "readme",
        "count": 1,
        "snippet": "una vez hm_trx_mensual",
    }


def test_busqueda_que_solo_coincide_en_la_ruta():
    hit = build_hits(
        [
            {
                "repo_name": "r",
                "path": "docs/m/technical/pipeline.md",
                "model_id": "m",
                "doc_type": "technical",
                "content": "Sin el término.",
            }
        ],
        "pipeline",
    )[0]
    assert hit["count"] == 1 and hit["snippet"] == "Sin el término."
