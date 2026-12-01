"""Arma el índice del Knowledge Center leyendo los repos directamente desde GitHub.

Lista los repos no archivados de ``--owner`` cuyo nombre empieza con ``--prefix``. De cada uno
clona solo ``README.md`` y ``docs/`` (clon parcial) y lo convierte en filas con
:func:`kc_indexer.records.build_records`. El resultado se escribe en un único JSON que la App
carga al arrancar.

Uso: ``python -m kc_indexer.build --owner <org> [--prefix coaa-] --out app/data/index.json``.
Se autentica con el ``gh`` del entorno (``GH_TOKEN`` en CI). Si un repo falla, no se escribe
nada y termina con error, así la App desplegada conserva el índice anterior.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from kc_indexer.records import build_records

DOC_PATHS = ["/README.md", "/docs/"]


def _run(*cmd: str, cwd: Path | None = None) -> str:
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def list_repos(owner: str, prefix: str) -> list[dict]:
    """Repos no archivados de ``owner`` con nombre ``prefix*``, ordenados por nombre.

    :param owner: Organización o usuario de GitHub.
    :param prefix: Prefijo del nombre, por ejemplo ``coaa-``.
    :returns: ``{name, url, description, topics}`` por repo.
    """
    raw = _run(
        "gh", "repo", "list", owner, "--no-archived", "--limit", "1000",
        "--json", "name,url,description,repositoryTopics",
    )  # fmt: skip
    repos = [
        {
            "name": r["name"],
            "url": r["url"],
            "description": r["description"] or "",
            "topics": [t["name"] for t in r["repositoryTopics"] or []],
        }
        for r in json.loads(raw)
        if r["name"].startswith(prefix)
    ]
    return sorted(repos, key=lambda r: r["name"])


def fetch(owner: str, repo: dict, dest: Path) -> dict:
    """Clona ``README.md`` y ``docs/`` de la rama por defecto y arma su manifest.

    :param owner: Organización o usuario de GitHub.
    :param repo: Entrada de :func:`list_repos`.
    :param dest: Carpeta destino (no debe existir).
    :returns: El manifest que espera :func:`build_records`. ``published_at`` es la fecha del último
        commit que tocó ``README.md`` o ``docs/`` (o ``None`` si nunca los tuvo).
    """
    _run("gh", "repo", "clone", f"{owner}/{repo['name']}", str(dest), "--", "--quiet", "--filter=blob:none", "--no-checkout")
    _run("git", "sparse-checkout", "set", "--no-cone", *DOC_PATHS, cwd=dest)
    _run("git", "checkout", "--quiet", cwd=dest)
    return {
        "kc_schema": 1,
        "repo": repo["name"],
        "sha": _run("git", "rev-parse", "HEAD", cwd=dest),
        "url": repo["url"],
        "published_at": _run("git", "log", "-1", "--format=%cI", "--", "README.md", "docs", cwd=dest) or None,
        "description": repo["description"],
        "topics": repo["topics"],
    }


def assemble(per_repo: list[dict], now: datetime) -> dict:
    """Une las filas de cada repo en el documento del índice, listo para ``json.dump``.

    :param per_repo: Resultados de :func:`build_records`, uno por repo.
    :param now: Instante en que se arma el índice.
    :returns: ``{generated_at, repos, models, docs, edges}``. Las fechas van en ISO 8601 y se
        descartan las columnas ``indexed_at``: la fecha del índice es ``generated_at``.
    """

    def clean(row: dict) -> dict:
        return {k: v.isoformat() if isinstance(v, datetime) else v for k, v in row.items() if k != "indexed_at"}

    index: dict = {"generated_at": now.isoformat()}
    for key in ("repos", "models", "docs", "edges"):
        index[key] = [clean(row) for records in per_repo for row in records[key]]
    return index


def main(argv: list[str] | None = None) -> int:
    """Arma el índice de todos los repos y lo escribe en ``--out``.

    :param argv: Argumentos de línea de comandos.
    :returns: 0 si todo salió bien; 1 si algún repo falló (no se escribe el archivo).
    """
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--owner", required=True, help="Organización o usuario de GitHub.")
    ap.add_argument("--prefix", default="coaa-", help="Prefijo de los repos a incluir (por defecto coaa-).")
    ap.add_argument("--out", required=True, type=Path, help="Archivo JSON de salida.")
    args = ap.parse_args(argv)

    now = datetime.now(UTC)
    repos = list_repos(args.owner, args.prefix)
    per_repo, failed = [], []
    with tempfile.TemporaryDirectory() as tmp:
        for repo in repos:
            try:
                snapshot = Path(tmp) / repo["name"]
                records = build_records(snapshot, fetch(args.owner, repo, snapshot), now)
                per_repo.append(records)
                print(f"{repo['name']}: {len(records['models'])} modelos, {len(records['docs'])} docs")
            except Exception as exc:  # se informan todos los fallos antes de terminar
                failed.append(repo["name"])
                detail = exc.stderr.strip() if isinstance(exc, subprocess.CalledProcessError) else repr(exc)
                print(f"{repo['name']}: FALLÓ: {detail}", file=sys.stderr)
    if failed:
        print(f"No se escribe el índice: fallaron {', '.join(failed)}.", file=sys.stderr)
        return 1
    if not repos:
        print(f"No se escribe el índice: {args.owner} no tiene repos {args.prefix}*.", file=sys.stderr)
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(assemble(per_repo, now), ensure_ascii=False), encoding="utf-8")
    print(f"Índice: {len(repos)} repos, {args.out.stat().st_size / 1e6:.1f} MB en {args.out}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
