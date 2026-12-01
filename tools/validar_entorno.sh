#!/usr/bin/env bash
# Valida que un workspace tenga lo que necesita el Knowledge Center: schema, Volume, Delta,
# file arrival trigger y credenciales. Solo crea objetos con prefijo kc_ y los borra al final, salvo el schema y el Volume.
#
# Uso:  tools/validar_entorno.sh <perfil> <catalogo> <schema>
# Ej.:  tools/validar_entorno.sh dev mi_catalogo knowledge_center
#
# No usa ni imprime credenciales: se autentica con el perfil del CLI. El flujo Vault → SP → PAT y
# los runners self-hosted se validan aparte, con un workflow de prueba en GitHub.
set -euo pipefail
P="$1"; CAT="$2"; SCH="$3"
VOL="/Volumes/$CAT/$SCH/kc_raw"
TMP=$(mktemp -d)
q() { databricks experimental aitools tools query "$1" --profile "$P" >/dev/null; }
ok() { printf '  OK  %s\n' "$1"; }

echo "1) Schema y Volume"
q "CREATE SCHEMA IF NOT EXISTS \`$CAT\`.\`$SCH\`"
q "CREATE VOLUME IF NOT EXISTS \`$CAT\`.\`$SCH\`.kc_raw"
databricks fs mkdir "dbfs:$VOL/_inbox" --profile "$P"
databricks fs mkdir "dbfs:$VOL/_smoke" --profile "$P"
echo '{"probe":1}' > "$TMP/p.json"
databricks fs cp "$TMP/p.json" "dbfs:$VOL/_smoke/p.json" --overwrite --profile "$P" >/dev/null
databricks fs cat "dbfs:$VOL/_smoke/p.json" --profile "$P" >/dev/null && ok "escritura y lectura en $VOL"

echo "2) Tabla Delta y MERGE"
q "CREATE TABLE IF NOT EXISTS \`$CAT\`.\`$SCH\`.kc_smoke (id INT, ts TIMESTAMP)"
q "MERGE INTO \`$CAT\`.\`$SCH\`.kc_smoke t USING (SELECT 1 id, current_timestamp() ts) s ON t.id = s.id WHEN NOT MATCHED THEN INSERT *"
ok "CREATE TABLE + MERGE"

echo "3) File arrival trigger (tarda unos minutos)"
cat > "$TMP/job.json" <<EOF
{"name": "kc-smoke-trigger",
 "trigger": {"pause_status": "UNPAUSED", "file_arrival": {"url": "$VOL/_inbox/", "min_time_between_triggers_seconds": 60, "wait_after_last_change_seconds": 60}},
 "tasks": [{"task_key": "noop", "spark_python_task": {"python_file": "dbfs:$VOL/_smoke/noop.py"}, "environment_key": "default"}],
 "environments": [{"environment_key": "default", "spec": {"environment_version": "2"}}]}
EOF
echo 'print("kc smoke ok")' > "$TMP/noop.py"
databricks fs cp "$TMP/noop.py" "dbfs:$VOL/_smoke/noop.py" --overwrite --profile "$P" >/dev/null
JOB=$(databricks jobs create --json "@$TMP/job.json" --profile "$P" -o json | python3 -c "import sys,json; print(json.load(sys.stdin)['job_id'])")
echo "   job $JOB creado. Se espera 3 min para que el trigger tome su línea base (el primer archivo no dispara)."
sleep 180
echo '{"probe":2}' > "$TMP/s.json"
databricks fs cp "$TMP/s.json" "dbfs:$VOL/_inbox/kc-smoke__$(date +%s).json" --profile "$P" >/dev/null
FIRED=no
for _ in $(seq 1 30); do
  N=$(databricks jobs list-runs --job-id "$JOB" --profile "$P" -o json | python3 -c "import sys,json; print(len(json.load(sys.stdin)))")
  [ "$N" != "0" ] && FIRED=yes && break
  sleep 20
done
[ "$FIRED" = yes ] && ok "el trigger disparó el job" || echo "  FALLA: el trigger no disparó en 10 min → usar el plan B (job programado que compara sha)"

echo "4) Limpieza"
databricks jobs delete "$JOB" --profile "$P"
q "DROP TABLE IF EXISTS \`$CAT\`.\`$SCH\`.kc_smoke"
databricks fs rm -r "dbfs:$VOL/_smoke" --profile "$P"
for f in $(databricks fs ls "dbfs:$VOL/_inbox" --profile "$P" | grep '^kc-smoke__' || true); do databricks fs rm "dbfs:$VOL/_inbox/$f" --profile "$P"; done
rm -rf "$TMP"
ok "limpieza (quedan el schema y el Volume kc_raw)"
