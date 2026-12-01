# Knowledge Center de Analytics

El Knowledge Center (KC) es una Databricks App de solo lectura que reúne en un solo lugar la
documentación de todos los repos `coaa-*` de Data y Analytics. Para cada proyecto muestra sus
modelos, la ficha de cada modelo, el linaje de las tablas que consume y produce, y la
documentación técnica generada con Sphinx.

La documentación se escribe y vive en cada repo. El KC arma un índice leyendo esos repos desde
GitHub y lo despliega dentro de la App, de forma programada o apenas un repo avisa que cambió.
Nadie tiene que cargar nada a mano, y el KC no usa Unity Catalog ni SQL warehouse.

Arquitectura técnica detallada, con diagramas: [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md).

![Arquitectura de referencia](docs/arquitectura.png)

Versión resumida para presentaciones: [`docs/arquitectura-resumen.png`](docs/arquitectura-resumen.png).

---

## Qué ofrece

| Pantalla | Ruta | Para qué sirve |
| --- | --- | --- |
| **Proyectos** | `#/` | Cards de todos los proyectos, con battlefield, estado de sus modelos, salud de la documentación y fecha del último cambio en su documentación. Filtros por battlefield y estado, «con alertas» y búsqueda por nombre |
| **Modelos** | `#/modelos` | Tabla de todos los modelos de todos los proyectos: estado, versión, algoritmo, métrica principal y salud |
| **Proyecto** | `#/p/<repo>` | README del repo, cards de sus modelos, linaje del proyecto y botón para abrir el repo en GitHub |
| **Modelo** | `#/p/<repo>/m/<modelo>` | Tres pestañas: **Ficha** (propósito, métricas, features, campos), **Linaje** (grafo, tabla por fase y el `lineage.md` original con su Mermaid) y **Documentación técnica** (los `.md` de Sphinx con navegación entre ellos) |
| **Linaje global** | `#/linaje` | Grafo de todas las tablas de todos los modelos, en vista resumida (fuente → resultado) o detallada. Al elegir una tabla se resalta lo que está aguas arriba y aguas abajo, y se ve qué modelos la escriben y cuáles la consumen |
| **Salud de la documentación** | `#/salud` | Qué está en producción en cada battlefield, qué modelos tienen documentación incompleta (ordenados por prioridad) y qué repos están desactualizados, sin README o con alertas |
| **Búsqueda** | `#/buscar?q=` | Búsqueda de texto en todos los documentos publicados (tablas, features, funciones), además de los nombres de proyectos y modelos |

- **URLs compartibles.** Cada pantalla, pestaña y documento tiene su propia URL.
- **Problemas visibles.** Si a un modelo le falta algo (ficha, linaje o documentación técnica) o
  algo está mal formado, la App lo muestra como alerta y nunca como error.
- **Fecha del índice.** La barra lateral muestra cuándo se armó el índice que se está viendo.

---

## Cómo funciona

1. **Disparo.** El workflow `kc-refresh` de este repo corre:
   - cada hora en días hábiles (horario configurable);
   - a mano, desde la pestaña Actions;
   - cuando un repo `coaa-*` avisa que cambió su documentación (aviso opcional, ver «Aviso
     inmediato desde un repo»).
2. **Armado del índice (GitHub Actions).** `kc_indexer.build`:
   - lista los repos no archivados del owner cuyo nombre empieza con `coaa-`;
   - de cada uno clona solo `README.md` y `docs/` de la rama por defecto (clon parcial);
   - valida la documentación contra el contrato y calcula la salud y las alertas;
   - escribe todo en un solo archivo, `app/data/index.json`.
3. **Despliegue.** El mismo workflow compila el frontend y despliega la App con el bundle de
   Databricks. El índice viaja dentro de la App.
4. **Consulta (Databricks App `kc_app`).** La App carga `index.json` al arrancar y responde todo
   desde memoria, incluida la búsqueda. El equipo entra con el SSO del workspace. La App no tiene
   recursos de datos: ni Unity Catalog, ni SQL warehouse, ni Volumes.

Si algún repo no se puede leer, el workflow no despliega y la App sigue mostrando el índice
anterior. Dos disparos seguidos se encolan y el último gana.

| Parte del índice | Contenido |
| --- | --- |
| `repos` | Un registro por repo: proyecto, battlefield, owner, descripción, fecha del último cambio de documentación, salud y alertas |
| `models` | Un registro por modelo: los campos de la ficha, métricas, features, tipo de linaje, estado de la documentación técnica, salud y alertas |
| `docs` | Un registro por documento, con su contenido completo |
| `edges` | Un registro por arista de linaje (tabla origen → tabla destino), por modelo y fase |

Desde el disparo hasta que el cambio se ve en la App pasan unos 3 a 5 minutos (armado, build y
despliegue).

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
| Desactualizado | Más de 90 días sin commits en `README.md` ni en `docs/` |

---

## Repos incluidos

Entran al KC todos los repos **no archivados** del owner configurado cuyo nombre empieza con
`coaa-`. Un repo no necesita ningún archivo ni credencial para aparecer: basta con que tenga
`README.md` o `docs/` en su rama por defecto. Los que no los tienen aparecen con alertas.

### Aviso inmediato desde un repo (opcional)

Sin aviso, los cambios aparecen en la siguiente corrida programada. Si un equipo quiere verlos
apenas hace push, agrega el workflow `notify` del repo `kc-workflows`:

```yaml
# .github/workflows/kc-notify.yml en el repo coaa-*
name: kc-notify
on:
  push:
    branches: [main]
    paths: ['docs/**', 'README.md']
jobs:
  notify:
    uses: <org>/kc-workflows/.github/workflows/notify.yml@v2
    with:
      kc_repo: <org>/analytics-knowledge-center
    secrets: inherit
```

Necesita el secreto `KC_DISPATCH_TOKEN` (en el repo o en la organización): un token que pueda
disparar workflows en este repo. No usa credenciales de Databricks.

---

## Estructura de este repo

| Carpeta o archivo | Contenido |
| --- | --- |
| `src/kc_indexer/` | El indexador. `contract.py`: reglas del contrato. `records.py`: convierte la documentación de un repo en registros. `build.py`: lee los repos desde GitHub y escribe `index.json` |
| `app/kc_app/` | Backend de la App. `main.py`: FastAPI, con la API, el log de accesos y los estáticos. `data.py`: carga del índice y armado de las respuestas |
| `app/data/` | El índice (`index.json`). Se genera con `tools/build_index.sh` y no se versiona |
| `app/static/` | Frontend compilado. Se genera con `tools/build_app.sh` y no se versiona |
| `frontend/` | Frontend en React + TypeScript (Vite). Pantallas en `src/*.tsx`. Lógica pura en `route.ts`, `graph.ts`, `links.ts` y `health.ts` |
| `databricks.yml`, `resources/` | Bundle de Databricks: la App `kc_app`, sus permisos y variables |
| `contract/` | JSON Schema de `metadata_model.json` |
| `tools/` | Ver la tabla siguiente |
| `tests/` | Pruebas del indexador y de la capa de datos de la App. `gen_mocks.py` genera los repos de ejemplo que usan |
| `.github/` | `kc-refresh.yml` (arma el índice y despliega la App), CI (`ci.yml`: lint, formato, pruebas y build en cada PR) y Dependabot |
| `docs/` | Arquitectura técnica (`ARQUITECTURA.md`), diagrama de referencia (`arquitectura.png`) y versión resumida para presentaciones (`arquitectura-resumen.png`); cada imagen se genera desde su `.html` |

| Herramienta | Uso |
| --- | --- |
| `tools/build_index.sh <owner> [prefijo]` | Arma `app/data/index.json` con los repos `<prefijo>*` (por defecto `coaa-`) del owner, usando `gh` |
| `tools/build_app.sh` | Compila el frontend en `app/static/` |

El workflow reutilizable del aviso opcional vive en el repo aparte `kc-workflows`.

### Qué está en este repo y qué vive fuera

Todo lo que se despliega en Databricks está aquí: el código de la App (backend y frontend), el
indexador, el bundle que define la App y sus permisos, y el workflow que arma y despliega.
Fuera de este repo quedan:

| Qué | Dónde vive | Cómo se obtiene o se crea |
| --- | --- | --- |
| Índice (`app/data/index.json`) | Se genera en cada corrida; no se versiona | `tools/build_index.sh` o el workflow `kc-refresh` |
| Frontend compilado (`app/static/`) | Se genera en cada despliegue; no se versiona | `tools/build_app.sh` (el código fuente está en `frontend/`) |
| Token de lectura de GitHub (`KC_GITHUB_TOKEN`) | GitHub Secrets de este repo o Vault | Lo crea un administrador de GitHub (cuenta de servicio); nunca se guarda en el repo |
| Service principal de despliegue y sus credenciales | Databricks y GitHub Secrets o Vault | Lo crea un administrador del workspace; nunca se guardan en el repo |
| Service principal de la App | Databricks, creado automáticamente con la App | No necesita permisos de datos |
| Workflow del aviso opcional | Repo `kc-workflows` (tag `v2`) | Cada repo `coaa-*` que lo quiera lo llama con `@v2` |

---

## Instalación y despliegue

**Requisitos**

- Databricks CLI 1.28 o superior.
- Node.js 20 o superior y npm, para compilar el frontend.
- `uv`, para el indexador y las pruebas de Python.
- GitHub CLI (`gh`) y `git`, para leer los repos. Los runners de GitHub ya los traen; un runner
  self-hosted tiene que tenerlos instalados.

**Targets y variables del bundle**

| Target | Uso | Quién despliega | Acceso a la App |
| --- | --- | --- | --- |
| `dev` (por defecto) | Desarrollo y pruebas | Una persona, con su perfil del CLI | Solo esa persona |
| `prod` | Uso del equipo (`mode: production`) | El service principal de despliegue, desde `kc-refresh` | El grupo `team_group` |

| Variable | Obligatoria | Descripción |
| --- | --- | --- |
| `app_name` | En `prod` | Nombre de la App: minúsculas, números y guiones, máximo 30 caracteres (en `dev`: `kc-<usuario>`) |
| `team_group` | En `prod` | Grupo de usuarios con acceso a la App |

Se pasan con `--var nombre=valor`, con variables de entorno `BUNDLE_VAR_<nombre>` (así lo hace el
workflow) o en `.databricks/bundle/<target>/variable-overrides.json` (esa carpeta está en
`.gitignore`).

**Primera instalación**

1. **Service principal de despliegue.** Un administrador del workspace lo crea y le genera un
   secreto OAuth. No necesita permisos de Unity Catalog: solo poder crear y desplegar Apps en el
   workspace.
2. **Token de lectura de GitHub.** Un token de una cuenta de servicio con lectura de los repos
   `coaa-*` (fine-grained PAT con *Contents: read* y *Metadata: read*, o el que entregue Vault).
3. **Configurar este repo** en *Settings → Secrets and variables → Actions*:

   | Tipo | Nombre | Contenido |
   | --- | --- | --- |
   | Secret | `KC_GITHUB_TOKEN` | El token del paso 2 |
   | Secret | `DATABRICKS_CLIENT_ID` | Application ID del service principal de despliegue |
   | Secret | `DATABRICKS_CLIENT_SECRET` | Su secreto OAuth |
   | Variable | `DATABRICKS_HOST` | URL del workspace. Mientras no exista, `kc-refresh` no corre |
   | Variable | `KC_TEAM_GROUP` | Grupo que usa la App |
   | Variable (opcional) | `KC_APP_NAME` | Nombre de la App (por defecto `knowledge-center`) |
   | Variable (opcional) | `KC_OWNER` | Organización de los repos (por defecto, la de este repo) |
   | Variable (opcional) | `KC_REPO_PREFIX` | Prefijo de los repos (por defecto `coaa-`) |
   | Variable (opcional) | `KC_TARGET` | Target del bundle (por defecto `prod`) |
   | Variable (opcional) | `KC_RUNNER` | Etiqueta del runner (por defecto `ubuntu-latest`) |

   Si las credenciales vienen de Vault, se reemplaza el bloque `env` del job por un paso que las
   obtenga y las exporte con los mismos nombres.
4. **Primera corrida:** *Actions → kc-refresh → Run workflow*. Al terminar, la App queda en
   *Compute → Apps* con el nombre configurado.

**Desplegar a mano** (por ejemplo, en `dev`):

```bash
tools/build_index.sh <org>
tools/build_app.sh
databricks bundle validate --strict -t <target>
databricks bundle deploy -t <target>
databricks bundle run kc_app -t <target>
```

`bundle deploy` actualiza la configuración y los archivos de la App; `bundle run kc_app` la
reinicia con el código y el índice nuevos.

**Si la App ya existe** (por ejemplo, se creó con otra configuración), se enlaza al target antes
del primer `deploy`, para no duplicarla:

```bash
databricks bundle deployment bind kc_app <app_name> -t <target> --auto-approve
```

---

## Operación

| Necesito… | Cómo |
| --- | --- |
| Ver los cambios ya, sin esperar la corrida programada | *Actions → kc-refresh → Run workflow*, o `gh workflow run kc-refresh` |
| Ver qué falló al armar el índice | El log de la corrida de `kc-refresh`: cada repo que falló aparece con `FALLÓ` y el error. Mientras tanto, la App sigue con el índice anterior |
| Saber de cuándo es el índice que se ve | La barra lateral de la App, o `/api/salud` |
| Ver los logs y accesos de la App | `databricks apps logs <app_name>`. Cada consulta registra `acceso user=<email> path=<ruta>` |
| Encender la App si está detenida | `databricks bundle run kc_app -t <target>` |
| Cambiar la frecuencia | El `cron` de `.github/workflows/kc-refresh.yml` (está en UTC) |

**Rotar credenciales.** Con OAuth M2M (secretos de 90 días):

```bash
databricks service-principal-secrets-proxy create <sp_id> --lifetime 7776000s -o json \
  | jq -r .secret | gh secret set DATABRICKS_CLIENT_SECRET -R <org>/analytics-knowledge-center
```

Después se borra el secreto anterior con `service-principal-secrets-proxy delete`. El token de
GitHub se rota igual: se genera uno nuevo y se actualiza `KC_GITHUB_TOKEN`. Si las credenciales
vienen de Vault, no hay nada que rotar en GitHub.

**Agregar un campo a la ficha**

1. Agregarlo a `contract/metadata_model.schema.json` y a `KNOWN_KEYS` en
   `src/kc_indexer/contract.py`.
2. Si necesita un lugar propio en la ficha, agregarlo en `records.py` y en `app/kc_app/data.py`.
   Si no, queda en `extra_json` y la App lo muestra en «Otros campos».
3. Agregar una prueba y correr `kc-refresh`.
4. Si el cambio es incompatible, subir `kc_schema` a 2. El indexador debe seguir leyendo la v1.

---

## Desarrollo local

```bash
# Calidad (lo mismo que corre el CI en cada PR)
uv sync --group dev
uv run ruff check src app tests && uv run ruff format --check src app tests
uv run pytest -q                             # indexador y capa de datos de la App
(cd frontend && npm ci && npm test && npm run build)   # grafo, enlaces, rutas, salud y tipos

# Backend local con un índice real (no necesita Databricks)
tools/build_index.sh <org>                   # o cualquier index.json, vía KC_INDEX=<ruta>
cd app && uv run --no-project -p 3.11 --with fastapi --with uvicorn uvicorn kc_app.main:app --port 8000

# Frontend con recarga en caliente (/api va al backend local)
cd frontend && npm run dev                   # http://localhost:5173
```

Variables de entorno de la App:

| Variable | Uso |
| --- | --- |
| `KC_INDEX` | Ruta del índice (por defecto `app/data/index.json`) |
| `KC_STALE_DAYS` | Días sin cambios de documentación para marcar un proyecto como desactualizado (90 por defecto) |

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
5. Después del merge, correr `kc-refresh` para desplegar.

Dependabot propone cada semana las actualizaciones de dependencias y acciones como PR agrupados.

---

## Solución de problemas

| Síntoma | Causa y solución |
| --- | --- |
| Hice push y no lo veo en la App | El cambio aparece en la siguiente corrida de `kc-refresh` (o al instante, si el repo tiene el aviso). Revisar que la corrida terminó bien y que el push fue a la rama por defecto |
| Un repo no aparece | Está archivado, su nombre no empieza con el prefijo, o el token de `KC_GITHUB_TOKEN` no tiene acceso a él |
| `kc-refresh` falla al armar el índice | Un repo no se pudo leer (token sin acceso o vencido). El log dice cuál; la App sigue con el índice anterior |
| `kc-refresh` no corre | Falta la variable `DATABRICKS_HOST` en el repo |
| Un modelo aparece con «Sin estado» o «fuera de catálogo» | `status` o `battlefield` faltan o tienen un valor fuera de la lista: corregir la ficha |
| El linaje dice «inferido» | `lineage.md` no tiene el front matter `steps`: agregarlo |
| «Técnica incompleta» | `index.md` enlaza archivos `.md` que no están en `technical/` |
| El primer despliegue de la App dice «No command to run» | Pasa la primera vez que arranca una App nueva. `bundle run` vuelve a desplegar solo |
| La App muestra «No se pudo cargar el índice» | La App se desplegó sin `app/data/index.json`. Correr `tools/build_index.sh` antes del deploy (el workflow lo hace solo) |
| `bundle deploy` sube miles de archivos | Hay un patrón amplio en `sync.include`. Solo debe incluir `app/static/**` y `app/data/**` |
