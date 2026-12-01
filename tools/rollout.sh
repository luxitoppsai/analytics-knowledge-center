#!/usr/bin/env bash
# Despliegue del workflow mínimo a todos los repos coaa-* de una organización.
#
# Uso: tools/rollout.sh <org> [--abrir-prs] [target]
#   Sin --abrir-prs solo reporta. Con --abrir-prs abre un PR (rama kc/publish-docs) en cada repo
#   que no tiene el workflow ni un PR abierto. Nunca hace push a main.
#   KC_WORKFLOWS_REPO cambia dónde vive el workflow reutilizable (por defecto <org>/kc-workflows).
#
# Salida: una tabla markdown con el estado de cada repo:
#   publicado      está en kc_repos (el índice ya lo tiene)
#   sin publicar   tiene el workflow en main pero aún no llegó al índice (¿secretos? ¿sin push?)
#   PR abierto     el PR con el workflow espera revisión
#   pendiente      no tiene el workflow ni PR
set -euo pipefail
cd "$(dirname "$0")/.."

ORG="${1:?Uso: tools/rollout.sh <org> [--abrir-prs] [target]}"
ABRIR=false; TARGET=dev
for a in "${@:2}"; do [[ "$a" == "--abrir-prs" ]] && ABRIR=true || TARGET="$a"; done
WF_PATH=.github/workflows/publish-docs.yml
BRANCH=kc/publish-docs
KC_WORKFLOWS_REPO="${KC_WORKFLOWS_REPO:-$ORG/kc-workflows}"

CFG=$(databricks bundle validate -t "$TARGET" -o json)
CAT=$(jq -r .variables.catalog.value <<<"$CFG")
SCH=$(jq -r .variables.schema.value <<<"$CFG")
WH=$(jq -r .variables.warehouse_id.value <<<"$CFG")
# Si el target fija un perfil se usa ese; si no, el del entorno (DATABRICKS_CONFIG_PROFILE o DEFAULT).
PROFILE=$(jq -r '.workspace.profile // empty' <<<"$CFG")
if [ -n "$PROFILE" ]; then export DATABRICKS_CONFIG_PROFILE="$PROFILE"; fi

# Repos ya indexados, con su fecha de publicación.
BODY=$(jq -nc --arg wh "$WH" --arg st "SELECT repo_name, CAST(published_at AS STRING) FROM \`$CAT\`.\`$SCH\`.kc_repos" \
  '{warehouse_id: $wh, statement: $st, wait_timeout: "50s"}')
INDEXED=$(databricks api post /api/2.0/sql/statements --json "$BODY" \
  | jq -r 'if .status.state == "SUCCEEDED" then (.result.data_array // [])[] | @tsv else error("consulta \(.status.state)") end')

workflow_yaml() {
  cat <<EOF
# Publica README.md y docs/ en el Knowledge Center de Analytics (contrato kc_schema 1).
name: publish-docs
on:
  push:
    branches: [main]
    paths: ['docs/**', 'README.md']
  workflow_dispatch:
jobs:
  publish:
    uses: $KC_WORKFLOWS_REPO/$WF_PATH@v1
    with:
      volume_root: /Volumes/$CAT/$SCH/kc_raw
    secrets: inherit
EOF
}

open_pr() {  # $1 = repo. Crea la rama desde la rama por defecto, agrega el workflow y abre el PR.
  local repo="$1" base sha
  base=$(gh api "repos/$ORG/$repo" -q .default_branch)
  sha=$(gh api "repos/$ORG/$repo/git/ref/heads/$base" -q .object.sha)
  gh api -X POST "repos/$ORG/$repo/git/refs" -f ref="refs/heads/$BRANCH" -f sha="$sha" >/dev/null
  gh api -X PUT "repos/$ORG/$repo/contents/$WF_PATH" -f branch="$BRANCH" \
    -f message="ci: publicar la documentación en el Knowledge Center de Analytics" \
    -f content="$(workflow_yaml | base64 | tr -d '\n')" >/dev/null
  gh pr create -R "$ORG/$repo" --base "$base" --head "$BRANCH" \
    --title "ci: publicar la documentación en el Knowledge Center de Analytics" \
    --body "Agrega el workflow mínimo que publica \`README.md\` y \`docs/\` en el Knowledge Center con cada push a main (contrato \`kc_schema 1\`). Solo copia archivos; no cambia código ni el build.

Antes de fusionar: el repo necesita los secretos \`DATABRICKS_CLIENT_ID\` y \`DATABRICKS_CLIENT_SECRET\` y la variable \`DATABRICKS_HOST\` (o el mecanismo de credenciales del equipo)."
}

REPOS=$(gh repo list "$ORG" --limit 1000 --no-archived --json name -q '.[].name | select(startswith("coaa-"))' | sort)
echo "| Repo | Estado | Detalle |"
echo "| --- | --- | --- |"
STATES=""  # bash 3.2 (macOS) no tiene arreglos asociativos
for repo in $REPOS; do
  published=$(awk -F'\t' -v r="$repo" '$1 == r {print $2}' <<<"$INDEXED")
  # Con 404, gh api escribe el cuerpo del error en stdout: se mira el código de salida.
  has_wf=$(gh api "repos/$ORG/$repo/contents/$WF_PATH" --silent 2>/dev/null && echo si || true)
  pr=$(gh pr list -R "$ORG/$repo" --head "$BRANCH" --state open --json url -q '.[0].url')
  if [[ -n "$published" ]]; then state="publicado"; detail="publicado el ${published%%.*}"
  elif [[ -n "$has_wf" ]]; then state="sin publicar"; detail="tiene el workflow; revisar secretos y la última ejecución de Actions"
  elif [[ -n "$pr" ]]; then state="PR abierto"; detail="$pr"
  elif $ABRIR; then state="PR abierto"; detail="$(open_pr "$repo")"
  else state="pendiente"; detail="sin workflow ni PR"
  fi
  STATES+="$state"$'\n'
  echo "| $repo | $state | $detail |"
done
echo
for s in publicado "sin publicar" "PR abierto" pendiente; do printf '%s: %s · ' "$s" "$(grep -cx "$s" <<<"$STATES" || true)"; done
echo "total: $(wc -w <<<"$REPOS" | tr -d ' ')"
