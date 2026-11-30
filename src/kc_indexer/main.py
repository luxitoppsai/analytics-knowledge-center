"""Punto de entrada del job ``kc-indexer``.

Procesa las señales de ``kc_raw/_inbox/``: por cada repo toma la señal más reciente, indexa su
snapshot ``kc_raw/<repo>/<sha>/`` en las tablas Delta y mueve la señal a ``_processed/`` (o a
``_failed/`` con el error). Un repo que falla no detiene a los demás.

Uso: ``main.py --root <raíz del bundle> --catalog <c> --schema <s> [--full]``. Con ``--full``
reindexa el último snapshot de cada repo presente en el Volume, haya o no señales (recuperación).
``--root`` es necesario porque en un job serverless el script corre sin ``__file__``.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

# tabla lógica -> (tabla Delta, columnas clave para el MERGE)
TABLES = {
    "repos": ("kc_repos", ["repo_name"]),
    "models": ("kc_models", ["repo_name", "model_id"]),
    "docs": ("kc_docs", ["repo_name", "path"]),
    "edges": ("kc_lineage_edges", ["repo_name", "model_id", "phase", "src_table", "dst_table"]),
}


def run_ddl(spark, root: Path, catalog: str, schema: str) -> None:
    """Crea las tablas si no existen (``<root>/sql/ddl.sql``)."""
    ddl = (root / "sql" / "ddl.sql").read_text(encoding="utf-8")
    ddl = ddl.replace("${catalog}", catalog).replace("${schema}", schema)
    body = "\n".join(line for line in ddl.splitlines() if not line.lstrip().startswith("--"))
    for stmt in (s.strip() for s in body.split(";")):
        if stmt:
            spark.sql(stmt)


def write_repo(spark, fq: str, repo: str, records: dict) -> None:
    """Reemplaza las filas de ``repo`` en las 4 tablas con un MERGE por tabla (idempotente)."""
    for key, (table, keys) in TABLES.items():
        target = f"{fq}.{table}"
        schema = spark.table(target).schema
        rows = [tuple(r.get(f.name) for f in schema.fields) for r in records[key]]
        spark.createDataFrame(rows, schema).createOrReplaceTempView("kc_src")
        on = " AND ".join(f"t.`{k}` <=> s.`{k}`" for k in keys)
        spark.sql(
            f"MERGE INTO {target} t USING kc_src s ON {on} "
            "WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT * "
            "WHEN NOT MATCHED BY SOURCE AND t.repo_name = :repo THEN DELETE",
            args={"repo": repo},
        )


def latest_snapshot(repo_dir: Path) -> dict | None:
    """Manifest del snapshot más reciente de un repo, según ``published_at``."""
    manifests = [json.loads(m.read_text()) for m in repo_dir.glob("*/manifest.json")]
    return max(manifests, key=lambda m: m.get("published_at", ""), default=None)


def index_one(spark, fq: str, root: Path, manifest: dict, force: bool) -> str:
    """Indexa el snapshot de un manifest. Devuelve un resumen de una línea."""
    repo, sha = manifest["repo"], manifest["sha"]
    snapshot = root / repo / sha
    if not (snapshot / "manifest.json").is_file():
        raise FileNotFoundError(f"No existe el snapshot {snapshot}")
    last = spark.sql(f"SELECT last_sha FROM {fq}.kc_repos WHERE repo_name = :repo", args={"repo": repo}).collect()
    if last and last[0][0] == sha and not force:
        return f"{repo}@{sha[:8]}: sin cambios"
    from kc_indexer.records import build_records

    records = build_records(snapshot, manifest, datetime.now(timezone.utc))
    write_repo(spark, fq, repo, records)
    for old in (d for d in (root / repo).iterdir() if d.is_dir() and d.name != sha):
        shutil.rmtree(old)  # conservar solo el snapshot vigente
    return f"{repo}@{sha[:8]}: {len(records['models'])} modelos, {len(records['docs'])} docs, {len(records['edges'])} aristas"


def main(argv: list[str] | None = None) -> int:
    """Procesa las señales pendientes (o todo el Volume con ``--full``).

    :param argv: Argumentos de línea de comandos.
    :returns: 0 si todo se indexó; 1 si algún repo falló (el job queda en rojo para alertar).
    """
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, type=Path, help="Raíz del bundle (contiene src/ y sql/).")
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--schema", required=True)
    ap.add_argument("--full", action="store_true")
    args = ap.parse_args(argv)

    sys.path.insert(0, str(args.root / "src"))
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    fq = f"`{args.catalog}`.`{args.schema}`"
    root = Path(f"/Volumes/{args.catalog}/{args.schema}/kc_raw")
    inbox, done, failed = root / "_inbox", root / "_processed", root / "_failed"
    for d in (inbox, done, failed):
        d.mkdir(parents=True, exist_ok=True)
    run_ddl(spark, args.root, args.catalog, args.schema)

    work: dict[str, tuple[dict, list[Path]]] = {}  # repo -> (manifest más reciente, señales)
    errors = 0
    for sig in sorted(inbox.glob("*.json")):
        try:
            m = json.loads(sig.read_text())
            prev = work.get(m["repo"])
            if prev is None or m.get("published_at", "") >= prev[0].get("published_at", ""):
                work[m["repo"]] = (m, (prev[1] if prev else []) + [sig])
            else:
                prev[1].append(sig)
        except (ValueError, KeyError) as exc:
            errors += 1
            shutil.move(str(sig), str(failed / sig.name))
            (failed / (sig.name + ".error.txt")).write_text(f"Señal ilegible: {exc}\n")
    if args.full:
        for repo_dir in (d for d in root.iterdir() if d.is_dir() and not d.name.startswith("_")):
            m = latest_snapshot(repo_dir)
            if m and m["repo"] not in work:
                work[m["repo"]] = (m, [])

    for repo, (manifest, signals) in sorted(work.items()):
        try:
            print(index_one(spark, fq, root, manifest, force=args.full))
            dest = done
        except Exception:  # un repo dañado no bloquea al resto
            errors += 1
            dest = failed
            print(f"{repo}: FALLÓ\n{traceback.format_exc()}")
            for sig in signals:
                (failed / (sig.name + ".error.txt")).write_text(traceback.format_exc())
        for sig in signals:
            shutil.move(str(sig), str(dest / sig.name))
    print(f"Listo: {len(work)} repos, {errors} errores.")
    return 1 if errors else 0


if __name__ == "__main__":
    # En serverless el script corre como notebook: cualquier sys.exit, incluso 0, marca el job como fallido.
    if main():
        raise RuntimeError("kc-indexer: uno o más repos fallaron; ver _failed/ en kc_raw.")
