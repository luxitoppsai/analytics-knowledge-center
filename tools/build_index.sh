#!/usr/bin/env bash
# Arma app/data/index.json con la documentación de los repos <prefijo>* de un owner de GitHub.
# Correr antes de `databricks bundle deploy` (en CI lo hace el workflow kc-refresh).
#
# Uso:  tools/build_index.sh <owner> [prefijo]      (prefijo por defecto: coaa-)
# Se autentica con `gh` (en CI, GH_TOKEN con lectura de esos repos).
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONPATH=src uv run --no-dev python -m kc_indexer.build --owner "$1" --prefix "${2:-coaa-}" --out app/data/index.json
