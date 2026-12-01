"""Genera repos ``coaa-mock-*`` de ejemplo (completo, multimodelo y desordenado) para las pruebas.

Uso: ``python3 gen_mocks.py <carpeta_destino>``. Cada repo queda en ``<destino>/<repo>``.
"""

import base64
import json
import sys
from pathlib import Path

PHASES = ["build_universe", "make_dataset", "make_features", "process_model"]
PNG_1PX = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")


def w(path: Path, text, binary=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text) if binary else path.write_text(text, encoding="utf-8")


def meta_json(m: dict) -> str:
    return json.dumps(m, ensure_ascii=False, indent=2) + "\n"


def lineage_md(model: str, phases: dict, output: str | None, v1: bool, mermaid: bool = True) -> str:
    """phases: {fase: [tablas leídas]}; output: tabla de resultado (escritura)."""
    out = []
    if v1:
        out.append("---\nkc_schema: 1\ntables:")
        for ph, tables in phases.items():
            for t in tables:
                out.append(f"  - name: {t}\n    phase: {ph}\n    access: read")
        if output:
            out.append(f"  - name: {output}\n    phase: process_model\n    access: write")
        out.append("---\n")
    out.append(f"# Linaje de datos: {model}\n")
    out.append("Tablas que consume el proceso de inferencia en cada fase, hasta la tabla donde se deja el resultado.\n")
    if mermaid:
        lines = ["```mermaid", "flowchart LR"]
        prev = None
        for i, (ph, tables) in enumerate(phases.items()):
            node = f"P{i}"
            lines.append(f"  {node}[{ph}]")
            for j, t in enumerate(tables):
                lines.append(f'  T{i}{j}[("{t}")] --> {node}')
            if prev:
                lines.append(f"  {prev} --> {node}")
            prev = node
        if output:
            lines.append(f'  {prev} --> OUT[("{output}")]')
        lines.append("```\n")
        out.append("\n".join(lines))
    for ph, tables in phases.items():
        out.append(f"## {ph}\n")
        out.append("\n".join(f"- `{t}`" for t in tables) if tables else "_Sin tablas de entrada._")
        out.append("")
    if output:
        out.append(f"## Tabla de salida\n\n- `{output}`: resultado de la inferencia.\n")
    return "\n".join(out)


def steps_for(sch: str, pfx: str, phases: dict, output: str | None) -> list:
    """Construye ``steps`` (contrato v1) con tablas intermedias en el sandbox."""
    sb = f"analytics_sandbox.{sch}.{pfx}"
    u, d, f = sb + "_universo", sb + "_dataset", sb + "_features"
    st = [
        {"phase": "build_universe", "inputs": phases["build_universe"], "output": u},
        {"phase": "make_dataset", "inputs": [u] + phases["make_dataset"], "output": d},
        {"phase": "make_features", "inputs": [d] + phases["make_features"], "output": f},
    ]
    if output:
        st.append({"phase": "process_model", "inputs": [f], "output": output})
    return st


def lineage_v1(model: str, steps: list) -> str:
    """lineage.md con front matter ``steps`` + secciones + Mermaid (contrato v1)."""
    fm = ["---", "kc_schema: 1", "steps:"]
    for s in steps:
        fm.append(f"  - phase: {s['phase']}")
        fm.append("    inputs: [" + ", ".join(s["inputs"]) + "]")
        fm.append(f"    output: {s['output']}")
    fm.append("---\n")
    mer = ["```mermaid", "flowchart LR"]
    ids = {}

    def nid(t):
        return ids.setdefault(t, f"T{len(ids)}")

    for s in steps:
        for i in s["inputs"]:
            mer.append(f'  {nid(i)}[("{i}")] -->|{s["phase"]}| {nid(s["output"])}[("{s["output"]}")]')
    mer.append("```\n")
    body = [
        f"# Linaje de datos: {model}\n",
        "Tablas que consume y genera cada fase del proceso de inferencia, hasta la tabla de resultado.\n",
        "\n".join(mer),
    ]
    for s in steps:
        body.append(f"## {s['phase']}\n")
        body.append("Consume:\n\n" + "\n".join(f"- `{i}`" for i in s["inputs"]) + "\n")
        body.append(f"Genera: `{s['output']}`\n")
    return "\n".join(fm) + "\n" + "\n".join(body)


def technical_files(model: str, pkg: str, only_index: bool = False) -> dict:
    """Simula la salida de sphinx-markdown-builder sobre los docstrings de ``src/``."""
    files = {
        "index.md": f"# Documentación técnica: {model}\n\n* [{pkg}.pipeline](pipeline.md)\n* [{pkg}.features](features.md)\n"
    }
    if only_index:
        return files
    files["pipeline.md"] = f"""# {pkg}.pipeline module

Orquestación del proceso de inferencia de `{model}`.

### {pkg}.pipeline.build_universe(fecha_corte: str) -> DataFrame

Construye el universo de clientes a puntuar en la fecha de corte.

* **Parámetros:**
  **fecha_corte** – Fecha de corte en formato `YYYY-MM-DD`.
* **Retorna:**
  Universo con una fila por cliente.

### {pkg}.pipeline.make_dataset(universo: DataFrame) -> DataFrame

Cruza el universo con las fuentes transaccionales.

* **Parámetros:**
  **universo** – Salida de `build_universe`.
* **Retorna:**
  Dataset base para construir features.

### {pkg}.pipeline.process_model(features: DataFrame) -> DataFrame

Carga el modelo registrado, calcula el score y escribe la tabla de salida.

* **Parámetros:**
  **features** – Salida de `make_features`.
* **Retorna:**
  Scores por cliente.
* **Lanza:**
  **ValueError** – Si faltan columnas esperadas por el modelo.
"""
    files["features.md"] = f"""# {pkg}.features module

### {pkg}.features.make_features(dataset: DataFrame) -> DataFrame

Calcula las variables del modelo a partir del dataset base.

* **Parámetros:**
  **dataset** – Salida de `make_dataset`.
* **Retorna:**
  Tabla de features lista para el modelo.
"""
    return files


SRC = '''"""Pipeline de inferencia (mock)."""


def build_universe(fecha_corte):
    """Construye el universo de clientes a puntuar.

    :param fecha_corte: Fecha de corte en formato ``YYYY-MM-DD``.
    :returns: Universo con una fila por cliente.
    """


def make_dataset(universo):
    """Cruza el universo con las fuentes transaccionales.

    :param universo: Salida de :func:`build_universe`.
    :returns: Dataset base.
    """


def process_model(features):
    """Calcula el score y escribe la tabla de salida.

    :param features: Salida de ``make_features``.
    :returns: Scores por cliente.
    :raises ValueError: Si faltan columnas esperadas por el modelo.
    """
'''


def base_repo(root: Path, pkg: str, readme: str | None):
    if readme is not None:
        w(root / "README.md", readme)
    w(root / ".gitignore", ".env\n__pycache__/\n.venv/\n")
    w(root / "src" / pkg / "__init__.py", "")
    w(root / "src" / pkg / "pipeline.py", SRC)
    w(
        root / "src" / pkg / "features.py",
        '"""Features (mock)."""\n\n\ndef make_features(dataset):\n'
        '    """Calcula las variables del modelo.\n\n    :param dataset: Dataset base.\n'
        '    :returns: Features.\n    """\n',
    )


def model(root, name, pkg, meta=None, meta_raw=None, lineage=None, technical=None):
    d = root / "docs" / name
    if meta is not None:
        w(d / "metadata_model.json", meta_json(meta))
    if meta_raw is not None:
        w(d / "metadata_model.json", meta_raw)
    if lineage is not None:
        w(d / "lineage" / "lineage.md", lineage)
    for fn, txt in (technical or {}).items():
        w(d / "technical" / fn, txt)


def meta(**kw):
    base = {
        "kc_schema": 1,
        "project": None,
        "battlefield": None,
        "model_name": None,
        "description": None,
        "version": "1.0.0",
        "status": "desarrollo",
        "model_type": "clasificacion",
        "algorithm": None,
        "framework": None,
        "owner": None,
        "target": None,
        "frequency": "mensual",
        "features": [],
        "metrics": {},
        "trained_at": None,
        "mlflow": None,
    }
    base.update(kw)
    return base


def completo(dest: Path):
    """2 modelos, todo completo, linaje con contrato v1 (front matter)."""
    root, pkg = dest / "coaa-mock-completo", "retencion_pyme"
    base_repo(
        root,
        pkg,
        "# Retención de clientes PyME\n\nModelos para anticipar la fuga de "
        "clientes PyME y priorizar acciones de recuperación.\n\n## Modelos\n\n"
        "- `rf_fuga_pyme`: fuga a 3 meses.\n- `xgb_Recuperacion_Pyme`: "
        "probabilidad de recuperar un cliente fugado.\n",
    )
    common = dict(project="Retención de clientes PyME", battlefield="an_bminor", owner="equipo-retencion")
    ph = {
        "build_universe": ["analytics_prod.clientes.hm_cliente_pyme", "analytics_prod.cuentas.hm_cuenta_mensual"],
        "make_dataset": ["analytics_prod.transacciones.hm_trx_mensual"],
        "make_features": ["analytics_prod.referencia.md_segmento"],
        "process_model": [],
    }
    model(
        root,
        "rf_fuga_pyme",
        pkg,
        meta=meta(
            **common,
            model_name="Fuga de clientes PyME",
            description="Probabilidad de que un cliente PyME deje de operar en 3 meses.",
            version="2.1.0",
            status="produccion",
            algorithm="RandomForest",
            framework="spark",
            target="flg_fuga_3m",
            features=["mto_saldo_prom_u6m", "num_trx_u3m", "antiguedad_meses"],
            metrics={"auc": 0.87, "ks": 0.52, "gini": 0.74},
            trained_at="2026-10-15T08:00:00Z",
            mlflow={"registered_model": "rf_fuga_pyme", "version": "7"},
        ),
        lineage=lineage_v1("rf_fuga_pyme", steps_for("retencion", "rf_fuga", ph, "analytics_prod.retencion.rs_fuga_pyme_score")),
        technical=technical_files("rf_fuga_pyme", pkg),
    )
    ph2 = dict(ph, make_features=["analytics_prod.retencion.rs_fuga_pyme_score"])
    model(
        root,
        "xgb_Recuperacion_Pyme",
        pkg,
        meta=meta(
            **common,
            model_name="Recuperación de clientes PyME",
            description="Probabilidad de recuperar un cliente PyME ya fugado.",
            version="0.4.0",
            status="desarrollo",
            algorithm="XGBoost",
            framework="xgboost",
            target="flg_recupera_6m",
            features=["meses_desde_fuga", "mto_ultimo_saldo"],
            metrics={"auc": 0.71},
            trained_at="2026-11-02T08:00:00Z",
        ),
        lineage=lineage_v1(
            "xgb_Recuperacion_Pyme",
            steps_for("retencion", "xgb_recup", ph2, "analytics_prod.retencion.rs_recuperacion_pyme_score"),
        ),
        technical=technical_files("xgb_Recuperacion_Pyme", pkg),
    )


def multimodelo(dest: Path):
    """4 modelos en el formato ACTUAL (sin front matter en linaje, sin kc_schema), con huecos."""
    root, pkg = dest / "coaa-mock-multimodelo", "propension"
    base_repo(
        root, pkg, "# Propensión de productos\n\nModelos de propensión a la compra de productos para campañas de captación.\n"
    )
    common = dict(project="Propensión de productos", battlefield="an_bminor", owner="equipo-captacion")

    def old(**kw):
        m = meta(**common, **kw)
        m.pop("kc_schema")
        return m

    ph = {
        "build_universe": ["analytics_prod.clientes.hm_cliente_mensual"],
        "make_dataset": ["analytics_prod.productos.hm_tenencia_productos", "analytics_prod.transacciones.hm_trx_mensual"],
        "make_features": ["analytics_prod.campanias.hm_respuesta_campania"],
        "process_model": [],
    }
    # 1) completo en formato actual
    model(
        root,
        "PropensionTC",
        pkg,
        meta=old(
            model_name="Propensión a tarjeta de crédito",
            version="3.0.1",
            status="produccion",
            algorithm="LightGBM",
            framework="lightgbm",
            target="flg_compra_tc_2m",
            metrics={"auc": 0.82, "lift_top10": 3.4},
            trained_at="2026-09-30T08:00:00Z",
        ),
        lineage=lineage_md("PropensionTC", ph, "analytics_prod.captacion.rs_propension_tc", v1=False),
        technical=technical_files("PropensionTC", pkg),
    )
    # 2) sin linaje
    model(
        root,
        "propension_seguros_lr",
        pkg,
        meta=old(
            model_name="Propensión a seguros",
            version="1.2.0",
            status="produccion",
            algorithm="LogisticRegression",
            framework="sklearn",
            metrics={"auc": 0.76},
        ),
        technical=technical_files("propension_seguros_lr", pkg),
    )
    # 3) technical incompleto (solo índice, enlaces rotos)
    model(
        root,
        "prop-cuenta-sueldo",
        pkg,
        meta=old(
            model_name="Propensión a cuenta sueldo",
            version="1.0.0",
            algorithm="RandomForest",
            framework="spark",
            metrics={"auc": 0.79},
        ),
        lineage=lineage_md("prop-cuenta-sueldo", ph, "analytics_prod.captacion.rs_propension_cts", v1=False),
        technical=technical_files("prop-cuenta-sueldo", pkg, only_index=True),
    )
    # 4) sin status, métricas vacías, linaje solo con Mermaid (sin secciones)
    m4 = old(model_name="Propensión hipotecaria", version="0.1.0", algorithm="CatBoost", framework="catboost")
    m4.pop("status")
    lin4 = lineage_md("modelo_hipotecario_2024", ph, "analytics_prod.captacion.rs_propension_hipotecario", v1=False)
    lin4 = lin4.split("## build_universe")[0]
    model(root, "modelo_hipotecario_2024", pkg, meta=m4, lineage=lin4, technical=technical_files("modelo_hipotecario_2024", pkg))


def desordenado(dest: Path):
    """Casos feos para probar la tolerancia del indexador."""
    root, pkg = dest / "coaa-mock-desordenado", "cobranzas"
    base_repo(root, pkg, readme=None)  # sin README
    # JSON inválido (coma final) y nombre de carpeta con espacios
    model(
        root,
        "Modelo Cobranza Temprana",
        pkg,
        meta_raw='{\n  "project": "Score de cobranza",\n  "battlefield": "an_riesgo",\n'
        '  "model_name": "Cobranza temprana",\n  "status": "produccion",\n}\n',
        lineage=lineage_md(
            "Modelo Cobranza Temprana",
            {
                "build_universe": ["analytics_prod.cobranza.hm_mora_diaria"],
                "make_dataset": [],
                "make_features": [],
                "process_model": [],
            },
            "analytics_prod.cobranza.rs_cobranza_temprana",
            v1=False,
        ),
    )
    # solo linaje, sin metadata ni technical
    model(
        root,
        "cobranza_tardia",
        pkg,
        lineage=lineage_md(
            "cobranza_tardia",
            {
                "build_universe": ["analytics_prod.cobranza.hm_mora_diaria"],
                "make_dataset": ["analytics_prod.cobranza.hm_gestiones"],
                "make_features": [],
                "process_model": [],
            },
            "analytics_prod.cobranza.rs_cobranza_tardia",
            v1=False,
        ),
    )
    # battlefield distinto al resto, claves desconocidas, estado fuera del catálogo,
    # linaje sin Mermaid, con tabla de 1 parte y fase faltante
    model(
        root,
        "score_contactabilidad",
        pkg,
        meta={
            "project": "Score de cobranza",
            "battlefield": "Cobranzas",
            "model_name": "Contactabilidad",
            "status": "piloto",
            "version": "v2",
            "metrics": {"auc": "0,68"},
            "sponsor": "Gerencia de Cobranzas",
            "comentarios": "pendiente recalibrar",
        },
        lineage=lineage_md(
            "score_contactabilidad",
            {
                "build_universe": ["tmp_universo_contacto"],
                "make_dataset": ["analytics_prod.cobranza.hm_contactos"],
                "process_model": [],
            },
            None,
            v1=False,
            mermaid=False,
        ),
    )
    # carpetas y archivos que NO son modelos
    w(root / "docs" / "assets" / "flujo.png", PNG_1PX, binary=True)
    w(root / "docs" / "notas.md", "# Notas sueltas\n\nPendiente documentar el modelo tardío.\n")


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    for fn in (completo, multimodelo, desordenado):
        fn(dest)
    print("ok")
