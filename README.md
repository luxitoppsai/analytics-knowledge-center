# analytics-knowledge-center

Knowledge Center de Analytics. Es una Databricks App de solo lectura que lista los repos `coaa-*`
y muestra la documentación de cada modelo: ficha, linaje y doc técnica.

La documentación vive en cada repo. GitHub Actions la publica en un Volume de Unity Catalog y un
job la indexa en tablas Delta.

- Contrato y decisiones: [`RFC.md`](RFC.md) (RFC-001, aceptado). Contrato de documentación
  `kc_schema 1` en §5.4. Esquema de la ficha: [`contract/metadata_model.schema.json`](contract/metadata_model.schema.json).
- Especificación de origen: [`GUIA.md`](GUIA.md). Maqueta de UI aprobada: [`docs/maqueta/`](docs/maqueta/).
- Segundo cerebro: ver [`PROJECT.md`](PROJECT.md).

## Arquitectura

```
push a main (coaa-*) ──► kc-workflows/publish-docs@v1
                           sube README + docs/ a kc_raw/<repo>/<sha>/ y al final la señal _inbox/<repo>__<sha>.json
                                   │ file arrival trigger (~2 min)
                                   ▼
                         job kc-indexer (serverless): por repo, MERGE idempotente en
                         kc_repos · kc_models · kc_docs (con contenido) · kc_lineage_edges
                         señal → _processed/ (o _failed/ con el error); borra snapshots viejos
                                   │
                                   ▼
                         Databricks App (FastAPI + React, fase 2) ──SQL──► Delta
```

| Carpeta | Contenido |
| --- | --- |
| `src/kc_indexer/` | `contract.py` y `records.py`: lógica pura y probada. `main.py`: entrada y salida con Spark y el Volume |
| `sql/ddl.sql` | Tablas del índice. El indexador lo ejecuta al arrancar y es idempotente |
| `resources/`, `databricks.yml` | Bundle: job `kc-indexer` con el trigger. Target `lab` = Free Edition |
| `tools/` | `gen_mocks.py` (repos mock), `validar_entorno.sh` (pruebas de la fase 0.3) |
| `tests/` | Pruebas del indexador con los 3 mocks |

El workflow de publicación vive en el repo aparte `luxitoppsai/kc-workflows`.

## Operación

```bash
uv run --group dev pytest -q                  # pruebas locales
databricks bundle validate --strict -t lab    # validar
databricks bundle deploy -t lab               # desplegar (antes de la primera publicación)
```

**Reindexar todo (recuperación).** Útil si se perdió una señal, cambió el indexador o se dañaron
las tablas. Corre el job con `--full`: toma el último snapshot de cada repo del Volume.

```bash
tools/reindexar.sh lab
```

**Ver qué falló.** Las señales con error quedan en `kc_raw/_failed/`, cada una con su
`.error.txt`. El job queda en rojo, pero los demás repos se indexan igual.

**Rotar credenciales (laboratorio).** El service principal `kc-lab-publisher` usa OAuth M2M y sus
secretos vencen a los 90 días.

```bash
databricks service-principal-secrets-proxy create <sp_id> --lifetime 7776000s -o json \
  | jq -r .secret | gh secret set DATABRICKS_CLIENT_SECRET -R luxitoppsai/<repo>
```

Después se borra el secreto anterior con `service-principal-secrets-proxy delete`. En el banco,
Vault entrega las credenciales y el PAT es de vida corta, así que no hay secretos que rotar en
GitHub.

**Agregar un campo al contrato.**

1. Agrégalo a `contract/metadata_model.schema.json` y a `KNOWN_KEYS` en `src/kc_indexer/contract.py`.
2. Si es una columna nueva, agrégala en `sql/ddl.sql` (`ALTER TABLE ... ADD COLUMN`) y en
   `records.py`. Si no, queda en `extra_json` sin cambios.
3. Agrega una prueba, despliega y reindexa con `--full`.
4. Si el cambio es incompatible, sube `kc_schema` a 2. El indexador debe seguir leyendo la v1.
