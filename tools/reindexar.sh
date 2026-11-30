#!/usr/bin/env bash
# Reindexa todo el Volume (modo --full) con el job kc-indexer desplegado por el bundle.
# Uso: tools/reindexar.sh [target]    (por defecto: lab)
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET="${1:-lab}"
CFG=$(databricks bundle validate -t "$TARGET" -o json)
ROOT=$(echo "$CFG" | jq -r .workspace.file_path)
CAT=$(echo "$CFG" | jq -r .variables.catalog.value)
SCH=$(echo "$CFG" | jq -r .variables.schema.value)
PROFILE=$(echo "$CFG" | jq -r .workspace.profile)
JOB=$(databricks bundle summary -t "$TARGET" -o json | jq -r .resources.jobs.kc_indexer.id)
BODY=$(jq -nc --argjson job "$JOB" --arg root "$ROOT" --arg cat "$CAT" --arg sch "$SCH" \
  '{job_id: $job, python_params: ["--root", $root, "--catalog", $cat, "--schema", $sch, "--full"]}')
echo "Reindexando $CAT.$SCH con el job ${JOB}…"
RUN=$(databricks jobs run-now --json "$BODY" --profile "$PROFILE" -o json)
echo "$RUN" | jq -r '"Resultado: \(.state.result_state)"'
TASK=$(echo "$RUN" | jq -r '.tasks[0].run_id')
databricks jobs get-run-output "$TASK" --profile "$PROFILE" -o json | jq -r '.logs // .error // ""' | tail -20
