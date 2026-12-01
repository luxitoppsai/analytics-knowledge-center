"""Pruebas del indexador contra los repos de ejemplo que genera ``gen_mocks.py``."""

import json
from datetime import UTC, datetime

import gen_mocks
import pytest

from kc_indexer.contract import parse_lineage, parse_metadata, technical_status
from kc_indexer.records import build_records

NOW = datetime(2026, 11, 30, tzinfo=UTC)


@pytest.fixture(scope="module")
def mocks(tmp_path_factory):
    dest = tmp_path_factory.mktemp("mocks")
    for fn in (gen_mocks.completo, gen_mocks.multimodelo, gen_mocks.desordenado):
        fn(dest)
    return dest


def build(mocks, repo):
    manifest = {
        "kc_schema": 1,
        "repo": repo,
        "sha": "abc123",
        "url": f"https://github.com/x/{repo}",
        "published_at": "2026-11-29T20:00:00Z",
        "description": "",
        "topics": [],
    }
    return build_records(mocks / repo, manifest, NOW)


def by_id(rows):
    return {m["model_id"]: m for m in rows}


def test_completo_contrato_v1(mocks):
    r = build(mocks, "coaa-mock-completo")
    repo, models = r["repos"][0], by_id(r["models"])
    assert set(models) == {"rf_fuga_pyme", "xgb_Recuperacion_Pyme"}
    assert repo["project_name"] == "Retención de clientes PyME" and repo["battlefield"] == "an_bminor"
    assert repo["doc_health_score"] == 100.0 and json.loads(repo["alerts_json"]) == []
    rf = models["rf_fuga_pyme"]
    assert rf["status"] == "produccion" and rf["lineage_source"] == "declarado" and rf["tech_status"] == "completa"
    assert json.loads(rf["metrics_json"]) == {"auc": 0.87, "ks": 0.52, "gini": 0.74}
    rf_edges = [e for e in r["edges"] if e["model_id"] == "rf_fuga_pyme"]
    assert len(rf_edges) == 7  # 2 + 2 + 2 + 1 entradas en las 4 fases
    final = [e for e in rf_edges if e["is_final_output"]]
    assert [e["dst_table"] for e in final] == ["analytics_prod.retencion.rs_fuga_pyme_score"]
    # la tabla intermedia une fases: es salida de build_universe y entrada de make_dataset
    assert any(e["phase"] == "make_dataset" and e["src_table"].endswith("rf_fuga_universo") for e in rf_edges)


def test_multimodelo_formato_heredado(mocks):
    r = build(mocks, "coaa-mock-multimodelo")
    models = by_id(r["models"])
    assert len(models) == 4
    tc = models["PropensionTC"]
    assert tc["lineage_source"] == "inferido" and tc["has_lineage"]
    tc_edges = [e for e in r["edges"] if e["model_id"] == "PropensionTC"]
    assert {e["dst_table"] for e in tc_edges} == {"analytics_prod.captacion.rs_propension_tc"}
    assert models["propension_seguros_lr"]["has_lineage"] is False
    assert models["propension_seguros_lr"]["health"] == 65.0
    assert models["prop-cuenta-sueldo"]["tech_status"] == "incompleta"
    hip = models["modelo_hipotecario_2024"]  # linaje solo con Mermaid, sin estado ni métricas
    assert hip["has_lineage"] and hip["status"] is None
    alerts = json.loads(hip["alerts_json"])
    assert any("status" in a for a in alerts) and any("métricas" in a for a in alerts)


def test_desordenado_no_rompe(mocks):
    r = build(mocks, "coaa-mock-desordenado")
    repo, models = r["repos"][0], by_id(r["models"])
    assert set(models) == {"Modelo Cobranza Temprana", "cobranza_tardia", "score_contactabilidad"}
    assert repo["has_readme"] is False
    assert repo["battlefield"] is None  # "Cobranzas" está fuera del catálogo: no se propaga al proyecto
    alerts = " ".join(json.loads(repo["alerts_json"]))
    assert "README" in alerts and "assets/" in alerts and "notas.md" in alerts
    assert models["Modelo Cobranza Temprana"]["has_model_card"] is False
    assert models["cobranza_tardia"]["has_model_card"] is False and models["cobranza_tardia"]["has_lineage"]
    sc = models["score_contactabilidad"]
    sc_alerts = " ".join(json.loads(sc["alerts_json"]))
    assert "Cobranzas" in sc_alerts and "piloto" in sc_alerts and "auc" in sc_alerts
    assert json.loads(sc["extra_json"])["sponsor"] == "Gerencia de Cobranzas"


def test_determinista(mocks):
    assert build(mocks, "coaa-mock-completo") == build(mocks, "coaa-mock-completo")


def test_claves_unicas_para_merge(mocks):
    for repo in ("coaa-mock-completo", "coaa-mock-multimodelo", "coaa-mock-desordenado"):
        r = build(mocks, repo)
        keys = [(e["model_id"], e["phase"], e["src_table"], e["dst_table"]) for e in r["edges"]]
        assert len(keys) == len(set(keys))
        assert len({d["path"] for d in r["docs"]}) == len(r["docs"])


def test_metadata_json_invalido():
    m = parse_metadata('{"project": "x",}')
    assert m["ok"] is False and "inválido" in m["alerts"][0]


def test_linaje_sin_nada():
    assert parse_lineage("# Linaje\n\nTexto libre.")["edges"] == []


def test_tecnica():
    assert technical_status({}) == ("ausente", ["No tiene documentación técnica."])
    state, _ = technical_status({"index.md": "[a](a.md) [b](b.md)", "a.md": "x"})
    assert state == "incompleta"


def test_indice_de_punta_a_punta(mocks, tmp_path, monkeypatch):
    """El JSON que arma kc_indexer.build es el que sirve la App, endpoint por endpoint."""
    from fastapi.testclient import TestClient
    from kc_app import data
    from kc_app.main import app

    from kc_indexer.build import assemble

    repos = ("coaa-mock-completo", "coaa-mock-multimodelo", "coaa-mock-desordenado")
    index = assemble([build(mocks, r) for r in repos], NOW)
    assert "indexed_at" not in index["docs"][0] and index["repos"][0]["published_at"].startswith("2026-11-29")
    path = tmp_path / "index.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("KC_INDEX", str(path))
    data.index.cache_clear()
    api = TestClient(app)

    assert api.get("/api/salud").json() == {"ok": True, "generated_at": NOW.isoformat()}
    cat = api.get("/api/catalogo").json()
    assert len(cat["repos"]) == 3 and len(cat["models"]) == 9 and cat["generated_at"] == NOW.isoformat()
    assert {e["repo"] for e in api.get("/api/linaje").json()} == set(repos)
    docs = api.get("/api/repos/coaa-mock-completo/docs").json()
    assert docs[0]["path"] == "README.md" and docs == sorted(docs, key=lambda d: d["path"])
    assert api.get("/api/doc", params={"repo": "coaa-mock-completo", "path": "README.md"}).json()["content"]
    assert api.get("/api/doc", params={"repo": "coaa-mock-completo", "path": "no.md"}).status_code == 404
    assert api.get("/api/buscar", params={"q": "HM_TRX"}).json()
    assert api.get("/api/buscar", params={"q": "ab"}).status_code == 400
    data.index.cache_clear()
