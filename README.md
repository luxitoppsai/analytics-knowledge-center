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
                         Databricks App kc_app (FastAPI + React) ──SQL warehouse──► Delta
```

| Carpeta | Contenido |
| --- | --- |
| `src/kc_indexer/` | `contract.py` y `records.py`: lógica pura y probada. `main.py`: entrada y salida con Spark y el Volume |
| `app/` | La App: `kc_app/main.py` (FastAPI) y `kc_app/data.py` (consultas y armado del catálogo). `app/static/` es el build del frontend y no se versiona |
| `frontend/` | React + TypeScript + Vite. Compila a `app/static/`. Rutas en `route.ts`, grafo de linaje en `graph.ts`, enlaces de documentos en `links.ts` (con pruebas en `logic.test.ts`) |
| `sql/ddl.sql` | Tablas del índice. El indexador lo ejecuta al arrancar y es idempotente |
| `resources/`, `databricks.yml` | Bundle: job `kc-indexer` con el trigger y la App `kc_app` con sus recursos. Target `lab` = Free Edition |
| `tools/` | `build_app.sh`, `reindexar.sh`, `rollout.sh`, `gen_mocks.py` (repos mock), `validar_entorno.sh` (pruebas de la fase 0.3) |
| `tests/` | Pruebas del indexador con los 3 mocks y del armado del catálogo de la App |

El workflow de publicación vive en el repo aparte `luxitoppsai/kc-workflows`.

## Operación

```bash
uv run --group dev pytest -q                  # pruebas locales (indexador y datos de la App)
(cd frontend && npm test)                     # pruebas del frontend (grafo, enlaces y rutas)
databricks bundle validate --strict -t lab    # validar
tools/build_app.sh                            # compilar el frontend en app/static
databricks bundle deploy -t lab               # desplegar job y App
databricks bundle run kc_app -t lab           # arrancar la App con el código nuevo
```

**La App.** Pantallas: proyectos (`#/`), modelos (`#/modelos`), linaje global (`#/linaje`), proyecto
(`#/p/<repo>`), modelo (`#/p/<repo>/m/<modelo>/<ficha|linaje|tecnica>`), salud de la documentación
(`#/salud`) y búsqueda en todos los documentos (`#/buscar?q=`). Todas las URL se pueden compartir.
«Actualizar ahora», en la barra lateral, vacía la caché de 2 minutos de la App; no reindexa. Corre con su propio service principal. Los recursos declarados en
`resources/kc_app.app.yml` le dan, al desplegar, `CAN_USE` sobre el warehouse y `SELECT` sobre las
tablas que lee; no tiene acceso al Volume. Para dar acceso al equipo se agrega `CAN_USE` sobre la App
(`permissions` en el target del banco). Cada llamada a la API deja en el log el usuario y la ruta:
`databricks apps logs <app>`.

Desarrollo local contra el laboratorio (en Mac Intel, `cryptography<46` evita compilarla):

```bash
cd app && DATABRICKS_CONFIG_PROFILE=lab DATABRICKS_WAREHOUSE_ID=<id> KC_CATALOG=workspace \
  KC_SCHEMA=knowledge_center uv run --no-project -p 3.11 --with fastapi --with uvicorn \
  --with 'databricks-sdk>=0.40' --with 'cryptography<46' uvicorn kc_app.main:app --port 8000
cd frontend && npm run dev                    # http://localhost:5173, /api va al uvicorn local
```

**Llevar el workflow a todos los repos.** `tools/rollout.sh <org>` reporta cada repo `coaa-*` como
publicado, sin publicar, con PR abierto o pendiente. Con `--abrir-prs` abre un PR (rama
`kc/publish-docs`) en los pendientes; nunca hace push a main. Si el workflow reutilizable vive en
otra organización, se indica con `KC_WORKFLOWS_REPO=<org>/kc-workflows`.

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
