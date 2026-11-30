#!/usr/bin/env bash
# Compila el frontend en app/static (lo sirve FastAPI). Correr antes de `databricks bundle deploy`.
set -euo pipefail
cd "$(dirname "$0")/../frontend"
npm ci --no-audit --no-fund
npm run build
