# Knowledge Center de Analytics

El Knowledge Center (KC) es una Databricks App de solo lectura que reúne en un solo lugar la
documentación de todos los repos `coaa-*` de Data y Analytics. Para cada proyecto muestra sus
modelos, la ficha de cada modelo, el linaje de las tablas que consume y produce, y la
documentación técnica generada con Sphinx.

La documentación se escribe y vive en cada repo. El KC guarda un reflejo que se actualiza solo,
unos minutos después de cada push a `main`. Nadie tiene que cargar nada a mano.

Arquitectura técnica detallada, con diagramas: [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md).

![Arquitectura de referencia](docs/arquitectura.png)

Versión resumida para presentaciones: [`docs/arquitectura-resumen.png`](docs/arquitectura-resumen.png).

---

## Qué ofrece

| Pantalla | Ruta | Para qué sirve |
| --- | --- | --- |
| **Proyectos** | `#/` | Cards de todos los proyectos, con battlefield, estado de sus modelos, salud de la documentación y fecha de la última publicación. Filtros por battlefield y estado, «con alertas» y búsqueda por nombre |
| **Modelos** | `#/modelos` | Tabla de todos los modelos de todos los proyectos: estado, versión, algoritmo, métrica principal y salud |
| **Proyecto** | `#/p/<repo>` | README del repo, cards de sus modelos, linaje del proyecto y botón para abrir el repo en GitHub |
| **Modelo** | `#/p/<repo>/m/<modelo>` | Tres pestañas: **Ficha** (propósito, métricas, features, campos), **Linaje** (grafo, tabla por fase y el `lineage.md` original con su Mermaid) y **Documentación técnica** (los `.md` de Sphinx con navegación entre ellos) |
| **Linaje global** | `#/linaje` | Grafo de todas las tablas de todos los modelos, en vista resumida (fuente → resultado) o detallada. Al elegir una tabla se resalta lo que está aguas arriba y aguas abajo, y se ve qué modelos la escriben y cuáles la consumen |
| **Salud de la documentación** | `#/salud` | Qué está en producción en cada battlefield, qué modelos tienen documentación incompleta (ordenados por prioridad) y qué repos están desactualizados, sin README o con alertas |
| **Búsqueda** | `#/buscar?q=` | Búsqueda de texto en todos los documentos publicados (tablas, features, funciones), además de los nombres de proyectos y modelos |

- **URLs compartibles.** Cada pantalla, pestaña y documento tiene su propia URL.
- **Problemas visibles.** Si a un modelo le falta algo (ficha, linaje o documentación técnica) o
  algo está mal formado, la App lo muestra como alerta y nunca como error.
- **Actualizar ahora.** El botón de la barra lateral vuelve a leer el índice al instante. Sin él,
  la App puede mostrar datos con hasta 2 minutos de antigüedad.

---

## Cómo funciona

1. **Publicación (GitHub Actions).** Cada repo `coaa-*` tiene un workflow mínimo que se dispara
   con un push a `main` que toque `docs/**` o `README.md`.
   - Ese workflow llama al workflow reutilizable `kc-workflows/publish-docs@v1`.
   - El reutilizable copia `README.md`, `docs/` y un `manifest.json` al Volume de Unity Catalog,
     en `kc_raw/<repo>/<sha>/`.
   - Al final escribe una señal en `kc_raw/_inbox/<repo>__<sha>.json`.
2. **Indexado (job `kc-indexer`).** La llegada de la señal dispara el job.
   - Lee el snapshot, valida la documentación contra el contrato y calcula la salud y las alertas.
   - Escribe el resultado en cuatro tablas Delta con un `MERGE` idempotente.
   - Mueve la señal a `_processed/`, o a `_failed/` con el error.
3. **Consulta (Databricks App `kc_app`).** La App lee esas tablas a través de un SQL warehouse,
   con su propio service principal y solo permisos de lectura. El equipo entra con el SSO del
   workspace.

| Tabla | Contenido |
| --- | --- |
| `kc_repos` | Un registro por repo: proyecto, battlefield, owner, descripción, última publicación, salud y alertas |
| `kc_models` | Un registro por modelo: los campos de la ficha, métricas, features, tipo de linaje, estado de la documentación técnica, salud y alertas |
| `kc_docs` | Un registro por documento, con su contenido completo |
| `kc_lineage_edges` | Un registro por arista de linaje (tabla origen → tabla destino), por modelo y fase |

Desde el push hasta que el cambio se ve en la App pasan unos 2 o 3 minutos.

---

## Cómo se documenta un repo `coaa-*`

```
coaa-<proyecto>/
├── README.md                          # descripción del proyecto (recomendado)
└── docs/
    └── <model_id>/                    # una carpeta por modelo; el nombre de la carpeta es el id
        ├── metadata_model.json        # ficha del modelo
        ├── lineage/lineage.md         # linaje de datos
        └── technical/*.md             # documentación técnica generada con Sphinx (index.md primero)
```

- Un repo puede tener uno o varios modelos. Cada modelo tiene su carpeta, aunque sea el único.
- Las subcarpetas de `docs/` que no tienen ficha, `lineage/` ni `technical/` (por ejemplo
  `assets/`) no se toman como modelos y se reportan como alerta.

### Ficha: `metadata_model.json`

```json
{
  "kc_schema": 1,
  "project": "Retención de clientes PyME",
  "battlefield": "an_bminor",
  "model_name": "Fuga de clientes PyME",
  "description": "Probabilidad de que un cliente PyME deje de operar en 3 meses.",
  "status": "produccion",
  "version": "2.1.0",
  "model_type": "clasificacion",
  "algorithm": "RandomForest",
  "framework": "spark",
  "owner": "equipo-retencion",
  "target": "flg_fuga_3m",
  "frequency": "mensual",
  "features": ["mto_saldo_prom_u6m", "num_trx_u3m", "antiguedad_meses"],
  "metrics": {"auc": 0.87, "ks": 0.52, "gini": 0.74},
  "trained_at": "2026-10-15T08:00:00Z",
  "mlflow": {"registered_model": "rf_fuga_pyme", "version": "7"}
}
```

- **Obligatorios:**
  - `project` y `model_name`;
  - `battlefield`: `an_bminor`, `an_bmayor`, `an_riesgo`, `an_tesore` o `an_coaam`;
  - `status`: `desarrollo`, `produccion` o `retirado`.
- **Métricas:** `metrics` debe tener valores numéricos (`0.87`, no `"0,87"`).
- **Campos extra:** los que no forman parte del contrato se guardan y se muestran en «Otros
  campos».
- **Esquema formal:** [`contract/metadata_model.schema.json`](contract/metadata_model.schema.json).

### Linaje: `lineage/lineage.md`

El linaje sigue las cuatro fases del proceso de inferencia: `build_universe → make_dataset →
make_features → process_model`. El front matter declara qué tablas consume y produce cada fase.
Debajo puede ir el texto y el Mermaid habitual, que la App muestra tal cual.

```markdown
---
kc_schema: 1
steps:
  - phase: build_universe
    inputs: [analytics_prod.clientes.hm_cliente_pyme]
    output: analytics_sandbox.retencion.rf_fuga_universo
  - phase: make_dataset
    inputs: [analytics_sandbox.retencion.rf_fuga_universo, analytics_prod.transacciones.hm_trx_mensual]
    output: analytics_sandbox.retencion.rf_fuga_dataset
  - phase: make_features
    inputs: [analytics_sandbox.retencion.rf_fuga_dataset]
    output: analytics_sandbox.retencion.rf_fuga_features
  - phase: process_model
    inputs: [analytics_sandbox.retencion.rf_fuga_features]
    output: analytics_prod.retencion.rs_fuga_pyme_score      # tabla de resultado
---

# Linaje de datos: rf_fuga_pyme

(secciones y diagrama Mermaid)
```

- Las tablas van con nombre completo, `catalogo.schema.tabla`.
- Si el archivo no tiene front matter, el KC deduce el linaje del Mermaid o de las secciones y lo
  marca como **inferido** (menor confianza).

### Salud de la documentación

| Nivel | Cálculo |
| --- | --- |
| Modelo | 45 puntos si la ficha es válida, más 35 si tiene linaje, más 20 si la documentación técnica está completa (10 si tiene enlaces a archivos no publicados) |
| Proyecto | 25% README más 75% del promedio de sus modelos |
| Desactualizado | Más de 90 días sin publicar |

---

## Conectar un repo `coaa-*`

Cada repo necesita este archivo en `.github/workflows/publish-docs.yml`:

```yaml
name: publish-docs
on:
  push:
    branches: [main]
    paths: ['docs/**', 'README.md']
  workflow_dispatch:
jobs:
  publish:
    uses: <org>/kc-workflows/.github/workflows/publish-docs.yml@v1
    with:
      volume_root: /Volumes/<catalog>/<schema>/kc_raw
    secrets: inherit
```

También necesita las credenciales del service principal publicador. Puede ser con los secretos
`DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET` y la variable `DATABRICKS_HOST`, o con el
mecanismo de credenciales del equipo.

Para conectar todos los repos de una vez:

```bash
tools/rollout.sh <org>                 # reporte: publicado | sin publicar | PR abierto | pendiente
tools/rollout.sh <org> --abrir-prs     # abre un PR con el workflow en cada repo pendiente
```

El script nunca hace push a `main`: todo cambio llega como PR, en la rama `kc/publish-docs`. Si
el workflow reutilizable vive en otra organización, se indica con
`KC_WORKFLOWS_REPO=<org>/kc-workflows`.

---

## Estructura de este repo

| Carpeta o archivo | Contenido |
| --- | --- |
| `src/kc_indexer/` | El job de indexado. `contract.py`: reglas del contrato. `records.py`: convierte un snapshot en filas. `main.py`: señales, Spark y `MERGE` |
| `app/kc_app/` | Backend de la App. `main.py`: FastAPI, con la API, la caché, el log de accesos y los estáticos. `data.py`: consultas al warehouse y armado de las respuestas |
| `app/static/` | Frontend compilado. Se genera con `tools/build_app.sh` y no se versiona |
| `frontend/` | Frontend en React + TypeScript (Vite). Pantallas en `src/*.tsx`. Lógica pura en `route.ts`, `graph.ts`, `links.ts` y `health.ts` |
| `sql/ddl.sql` | Definición de las cuatro tablas. El job la ejecuta al arrancar (es idempotente) |
| `sql/grants.sql` | Permisos mínimos por identidad, para que los revise un administrador |
| `databricks.yml`, `resources/` | Bundle de Databricks: el job `kc-indexer` y la App `kc_app`, con sus recursos y variables |
| `contract/` | JSON Schema de `metadata_model.json` |
| `tools/` | Ver la tabla siguiente |
| `tests/` | Pruebas del indexador y de la capa de datos de la App. `gen_mocks.py` genera los repos de ejemplo que usan |
| `.github/` | CI (`ci.yml`: lint, formato, pruebas y build en cada PR) y Dependabot |
| `docs/` | Arquitectura técnica (`ARQUITECTURA.md`), diagrama de referencia (`arquitectura.png`) y versión resumida para presentaciones (`arquitectura-resumen.png`); cada imagen se genera desde su `.html` |

| Herramienta | Uso |
| --- | --- |
| `tools/build_app.sh` | Compila el frontend en `app/static/` |
| `tools/reindexar.sh [target]` | Reindexa todo el Volume (el job con `--full`) |
| `tools/rollout.sh <org> [--abrir-prs]` | Reporta y conecta los repos `coaa-*` |
| `tools/validar_entorno.sh <perfil> <catalogo> <schema>` | Comprueba un workspace nuevo: schema, Volume, Delta, trigger y credenciales |

El workflow reutilizable de publicación vive en el repo aparte `kc-workflows`.

### Qué está en este repo y qué vive fuera

Todo lo que se despliega en Databricks está aquí: el código de la App (backend y frontend), el
código del job de indexado, el bundle que define el job, la App y los permisos de lectura de la
App, la definición de las tablas y las herramientas de operación. Fuera de este repo quedan:

| Qué | Dónde vive | Cómo se obtiene o se crea |
| --- | --- | --- |
| Frontend compilado (`app/static/`) | Se genera en cada despliegue; no se versiona | `tools/build_app.sh` (el código fuente está en `frontend/`) |
| Workflow reutilizable de publicación | Repo `kc-workflows` (tag `v1`) | Se versiona allí; los repos `coaa-*` lo llaman con `@v1` |
| Workflow mínimo de cada repo | `.github/workflows/publish-docs.yml` en cada `coaa-*` | `tools/rollout.sh <org> --abrir-prs` abre el PR que lo agrega |
| Schema y Volume `kc_raw` | Unity Catalog | Se crean una vez con el SQL del paso 1 de la instalación |
| Service principal publicador y sus credenciales | Databricks (cuenta o workspace) y GitHub Secrets o Vault | Los crea un administrador; nunca se guardan en el repo |
| Service principal de la App | Databricks, creado automáticamente con la App | Sus permisos los otorga `bundle deploy` |
| Datos del índice (tablas `kc_*` y contenido del Volume) | Unity Catalog | Los produce el job; se regeneran con `tools/reindexar.sh` |

---

## Instalación y despliegue

**Requisitos**

- Databricks CLI 1.28 o superior, con un perfil autenticado.
- Un SQL warehouse.
- Node.js 20 o superior y npm, para compilar el frontend.
- `uv`, para las pruebas de Python.

**Primera instalación en un workspace**

1. Crear el schema y el Volume. Las tablas las crea el job solo.
   ```sql
   CREATE SCHEMA IF NOT EXISTS <catalog>.<schema>;
   CREATE VOLUME IF NOT EXISTS <catalog>.<schema>.kc_raw;
   ```
2. Crear el service principal publicador y otorgar los permisos de `sql/grants.sql`.
3. Elegir el target y darle valores a sus variables. Los valores no se versionan.

   | Target | Uso | Quién despliega | Acceso a la App |
   | --- | --- | --- | --- |
   | `dev` (por defecto) | Desarrollo y pruebas | Una persona, con su perfil del CLI | Solo esa persona |
   | `prod` | Uso del equipo (`mode: production`) | El service principal de despliegue, idealmente desde CI | El grupo `team_group` |

   | Variable | Obligatoria | Descripción |
   | --- | --- | --- |
   | `catalog` | Sí | Catálogo de Unity Catalog del índice |
   | `schema` | No (`knowledge_center`) | Schema con el Volume `kc_raw` y las tablas `kc_*` |
   | `warehouse_id` | Sí | SQL warehouse que usa la App |
   | `app_name` | En `prod` | Nombre de la App: minúsculas, números y guiones, máximo 30 caracteres (en `dev`: `kc-<usuario>`) |
   | `team_group` | En `prod` | Grupo de usuarios con acceso a la App |

   Se pasan con `--var nombre=valor` o, para no repetirlos, en
   `.databricks/bundle/<target>/variable-overrides.json` (esa carpeta está en `.gitignore`):

   ```json
   {"catalog": "<catalog>", "warehouse_id": "<id>", "app_name": "kc-analytics", "team_group": "<grupo>"}
   ```

   En `prod`, el job corre con la identidad que despliega. Por eso se despliega autenticado como
   el service principal de despliegue, con los permisos de `sql/grants.sql` §2.
4. Desplegar, **antes de la primera publicación**: el trigger toma como línea base los archivos
   que ya existen.
   ```bash
   tools/build_app.sh
   databricks bundle validate --strict -t <target>
   databricks bundle deploy -t <target>
   databricks bundle run kc_app -t <target>
   ```

**Actualizar después de un cambio de código:** los mismos cuatro comandos. `bundle deploy`
actualiza el job y la App y le otorga al service principal de la App los permisos de lectura.
`bundle run kc_app` despliega el código nuevo de la App.

**Si el job o la App ya existen** (por ejemplo, se crearon con otra configuración), se enlazan al
target antes del primer `deploy`, para no duplicarlos:

```bash
databricks bundle deployment bind kc_indexer <job_id> -t <target> --auto-approve
databricks bundle deployment bind kc_app <app_name> -t <target> --auto-approve
```

---

## Operación

| Necesito… | Cómo |
| --- | --- |
| Ver si un repo se está publicando | `tools/rollout.sh <org>` y, en GitHub, la pestaña Actions del repo |
| Ver qué falló al indexar | Carpeta `kc_raw/_failed/` del Volume: cada señal trae su `.error.txt`. El job queda en rojo, pero los demás repos se indexan igual |
| Reindexar todo (se perdió una señal, cambió el indexador o se dañaron las tablas) | `tools/reindexar.sh <target>` |
| Ver los logs y accesos de la App | `databricks apps logs <app_name>`. Cada consulta registra `acceso user=<email> path=<ruta>` |
| Ver los cambios sin esperar la caché | Botón **Actualizar ahora** en la App |
| Encender la App si está detenida | `databricks bundle run kc_app -t <target>` |

**Rotar credenciales.** Con OAuth M2M (secretos de 90 días):

```bash
databricks service-principal-secrets-proxy create <sp_id> --lifetime 7776000s -o json \
  | jq -r .secret | gh secret set DATABRICKS_CLIENT_SECRET -R <org>/<repo>
```

Después se borra el secreto anterior con `service-principal-secrets-proxy delete`. Si las
credenciales vienen de Vault con un PAT de vida corta, no hay nada que rotar en GitHub.

**Agregar un campo a la ficha**

1. Agregarlo a `contract/metadata_model.schema.json` y a `KNOWN_KEYS` en
   `src/kc_indexer/contract.py`.
2. Si necesita columna propia, agregarla en `sql/ddl.sql` (`ALTER TABLE ... ADD COLUMN`) y en
   `records.py`. Si no, queda en `extra_json` y la App lo muestra en «Otros campos».
3. Agregar una prueba, desplegar y reindexar con `tools/reindexar.sh`.
4. Si el cambio es incompatible, subir `kc_schema` a 2. El indexador debe seguir leyendo la v1.

---

## Desarrollo local

```bash
# Calidad (lo mismo que corre el CI en cada PR)
uv sync --group dev
uv run ruff check src app tests && uv run ruff format --check src app tests
uv run pytest -q                             # indexador y capa de datos de la App
(cd frontend && npm ci && npm test && npm run build)   # grafo, enlaces, rutas, salud y tipos

# Backend contra un workspace real (usa el perfil del CLI)
cd app && DATABRICKS_CONFIG_PROFILE=<perfil> DATABRICKS_WAREHOUSE_ID=<id> \
  KC_CATALOG=<catalog> KC_SCHEMA=<schema> \
  uv run --no-project -p 3.11 --with fastapi --with uvicorn --with 'databricks-sdk>=0.40' \
  uvicorn kc_app.main:app --port 8000

# Frontend con recarga en caliente (/api va al backend local)
cd frontend && npm run dev                   # http://localhost:5173
```

En Mac Intel conviene agregar `--with 'cryptography<46'` al comando del backend, para no
compilar `cryptography`.

Variables de entorno de la App:

| Variable | Uso |
| --- | --- |
| `DATABRICKS_WAREHOUSE_ID` | Warehouse de las consultas. En Databricks lo inyecta el recurso `sql-warehouse` |
| `KC_CATALOG` y `KC_SCHEMA` | Dónde están las tablas `kc_*` |
| `KC_STALE_DAYS` | Días sin publicar para marcar un proyecto como desactualizado (90 por defecto) |

---

## Cómo contribuir

1. Trabajar en una rama y abrir un PR contra `main`. Nunca se hace push directo a `main`.
2. El CI (`.github/workflows/ci.yml`) tiene que pasar: lint y formato de Python (`ruff`),
   pruebas de Python y del frontend, y build del frontend con chequeo de tipos.
3. Si el cambio toca el contrato de documentación, actualizar `contract/`, las pruebas y la
   sección «Cómo se documenta un repo `coaa-*`» de este README.
4. Si el cambio toca la arquitectura, actualizar `docs/ARQUITECTURA.md` y, si corresponde, el
   diagrama (`docs/arquitectura.html` y su captura `docs/arquitectura.png`, y la versión resumida si
   aplica).
5. Después del merge, desplegar con los comandos de «Instalación y despliegue».

Dependabot propone cada semana las actualizaciones de dependencias y acciones como PR agrupados.

---

## Solución de problemas

| Síntoma | Causa y solución |
| --- | --- |
| Hice push y el repo no aparece | El push no tocó `docs/**` ni `README.md`, o falló el workflow (revisar Actions). Si el job recién se creó, el primer archivo no lo dispara: correr `tools/reindexar.sh` |
| El job falla con `waitAfterLastChangeSeconds must be greater than 60` | El trigger exige al menos 60 s de espera |
| Un modelo aparece con «Sin estado» o «fuera de catálogo» | `status` o `battlefield` faltan o tienen un valor fuera de la lista: corregir la ficha |
| El linaje dice «inferido» | `lineage.md` no tiene el front matter `steps`: agregarlo |
| «Técnica incompleta» | `index.md` enlaza archivos `.md` que no están en `technical/` |
| El primer despliegue de la App dice «No command to run» | Pasa la primera vez que arranca una App nueva. `bundle run` vuelve a desplegar solo |
| La App muestra «No se pudo cargar el índice» | El warehouse no está disponible o el service principal perdió permisos. Revisar `databricks apps logs <app_name>` |
| `bundle deploy` sube miles de archivos | Hay un patrón amplio en `sync.include`. Solo debe incluir `app/static/**` |
