---
type: rfc
proyecto: "analytics-knowledge-center"
rfc: RFC-001
estado: aceptado   # borrador | en-revision | aceptado | rechazado | superado
fecha: 2026-11-29
fecha_aceptado: 2026-11-29
fase_actual: 4  # resultados en §6.5; esperando validación de las preguntas de gobierno
tags: [rfc, contrato]
---

# RFC-001: Knowledge Center de Analytics

> Contrato de lo que se va a construir. **No se programa hasta que `estado: aceptado`.**
> La especificación de origen es [`GUIA.md`](GUIA.md). Este RFC la convierte en contrato
> y registra lo que se valide o cambie en cada fase.

## 1. Contexto y problema

Los repositorios `coaa-*` de Data y Analytics documentan cada modelo en su propio repo:
README, model card, linaje y documentación técnica. No existe un lugar único donde ver qué
proyectos hay, qué modelos tienen, su estado y qué tan completa está su documentación.

Restricciones del entorno: GitHub Pages no está habilitado y no se puede usar una GitHub App.
Sí hay runners self-hosted que llegan al workspace de Databricks, y Vault entrega las
credenciales de un service principal.

**Sin acceso a repos reales.** El contrato se construye con **repos mock** que reproducen lo que
Luis describe de los repos reales. Ningún contenido del banco entra a este repo.

## 2. Objetivo

Una Databricks App de solo lectura que:

- lista cada repo `coaa-*` con sus datos clave;
- abre la documentación de cada modelo;
- se mantiene al día sola con cada push a `main` de esos repos.

"Hecho" quiere decir que un push a `main` en un repo `coaa-*` se ve reflejado en la App en
pocos minutos, sin ningún paso manual.

## 3. Alcance

**Dentro**

- Dashboard con un renglón por repo `coaa-*`: proyecto, battlefield, modelos, estado y frescura.
- Página de proyecto con el README y navegación por modelo: model card, linaje, doc técnica y
  enlace al repo.
- Publicación automática desde GitHub Actions hacia un Volume de Unity Catalog, e indexado en
  tablas Delta.

**Fuera**

- Repos `lhcl-*`, que pertenecen a Data.
- Edición de documentos desde la App.
- GitHub Pages, GitHub App y cualquier solución basada en Docusaurus.

## 4. Decisiones acordadas (de la guía, sección 3)

Estas decisiones no se reabren sin una razón técnica concreta.

| Tema | Decisión |
| --- | --- |
| Hosting | Databricks App |
| Fuente de verdad | Cada repo `coaa-*`. Volume y Delta son un reflejo de solo lectura |
| Ingesta | Push desde GitHub Actions al hacer push a `main`, sin polling |
| Runners | Self-hosted, ya validados contra el workspace |
| Autenticación | Vault, service principal y PAT de Databricks de vida corta |
| Almacenamiento | UC Volume `kc_raw` como zona de aterrizaje (una carpeta por `sha`) y tablas Delta en `<catalog>.<schema>`. **El contenido de los `.md` también va a Delta** y la App solo consulta Delta (ADR-001, cambia la guía) |
| Disparo del indexado | File arrival trigger sobre `_inbox/` |
| Seguridad de la App | Solo lectura, service principal propio, SSO del workspace. Todo el equipo ve todo, sin restricción por grupo |
| Stack de la App | FastAPI + React: frontend compilado en CI y servido por el mismo FastAPI (ADR-002, cambia la guía) |
| Infraestructura como código | Databricks Asset Bundles |

**Reglas transversales:** ningún secreto aparece en logs, repos ni archivos; todo proceso es
idempotente; los cambios en repos del equipo van siempre por pull request.

## 5. Contrato de documentación (cerrado: `kc_schema: 1`, 2026-11-29)

El contrato se construyó a partir de la descripción de los repos reales (§5.1), con las brechas
contra la guía (§5.2). La versión vigente es la §5.4. Los ejemplos válidos e inválidos están en
los repos mock `coaa-mock-*`.

### 5.1 Cómo son hoy los repos `coaa-*` (descripción de Luis, 2026-11-29)

```text
<repo>/
  README.md
  src/                         # código
  docs/
    <nombre_modelo>/           # 1..N modelos por repo, sin estándar de nombres
      metadata_model.json      # metadata del modelo = model card
      lineage/*.md             # tablas consumidas por fase: build_universe,
                               #   make_dataset, make_features, process_model
      technical/*.md           # documentación técnica generada desde docstrings Sphinx
```

- Hay unos 60 repos y la cifra sigue creciendo.
- Cada repo tiene al menos 1 modelo y no hay máximo.
- El contenido de `metadata_model.json` no está definido: se propone en este RFC. Incluye `battlefield` y `status`.
- Hay 5 battlefields: `an_bminor`, `an_bmayor`, `an_riesgo`, `an_tesore` y `an_coaam`.

### 5.2 Brechas contra el contrato de la guía

| # | Guía | Realidad | Propuesta |
| --- | --- | --- | --- |
| 1 | `docs/models/<model_id>/` | `docs/<nombre_modelo>/` | Adaptar el contrato: cada subcarpeta de `docs/` es un modelo |
| 2 | `model_card.md` con front matter | `metadata_model.json` | Adaptar el contrato: la model card es el JSON y la App la dibuja como ficha. Es más fiable que parsear front matter |
| 3 | `lineage.md` con `tables:` | Un `lineage/*.md` con una sección por fase y un Mermaid hasta la tabla final | Para dibujar el grafo de dependencias (las tablas X, Y y Z generan A, y A genera B) hacen falta las **entradas y la salida de cada fase**, no solo una lista de tablas. Se propone un front matter `steps: [{phase, inputs[], output}]`. Sin front matter, se infiere del Mermaid con menor confianza. Esto reemplaza `kc_table_usage` por una tabla de aristas `kc_lineage_edges` (de, a, modelo, fase) |
| 4 | Un solo `api.md` | `technical/*.md`, varios archivos | Indexar cada `.md` como `doc_type = technical`. La App los lista dentro de la pestaña |
| 5 | `model_id` en minúsculas y estable | Sin estándar de nombres | `model_id` es el nombre de la carpeta tal cual. La App lo codifica en la URL. Renombrar la carpeta equivale a crear un modelo nuevo |
| 6 | `project` y `battlefield` en el front matter | No están registrados | Van en `metadata_model.json`, junto con `status`. El proyecto se deriva de sus modelos |

### 5.3 Entorno de pruebas

Databricks Community Edition ya no existe: la reemplazó **Free Edition**, que sí sirve como
laboratorio con datos mock y para uso no comercial. Lo que confirma la documentación oficial:

- Tiene Jobs, con un máximo de 5 tareas concurrentes.
- Permite hasta 3 Apps, que se detienen solas a las 24 h.
- Tiene 1 SQL warehouse 2X-Small y solo cómputo serverless.

Lo que no confirma y hay que probar:

- Si hay file arrival trigger.
- Si se pueden crear PAT y service principals, porque Free Edition no da acceso a las APIs de
  cuenta.
- Si hay acceso desde un CI externo.

Free Edition no tiene SSO. La validación final se hace en el workspace del banco.

Luis confirma (2026-11-29) que su Free Edition tiene Apps y Volumes. En el laboratorio, GitHub
Actions se autentica con un service principal del workspace y sus secretos OAuth M2M guardados
en GitHub Secrets. En el banco se usa el flujo Vault → SP → PAT. La fase 0.3 lo valida.

#### Resultados de la fase 0.3 en el laboratorio (2026-11-30, Free Edition, perfil `lab`)

| # | Prueba | Resultado |
| --- | --- | --- |
| 1 | Crear schema `workspace.knowledge_center` y Volume administrado `kc_raw`; escribir y leer archivos | OK |
| 2 | Crear una tabla Delta y hacer `MERGE` idempotente desde el warehouse 2X-Small | OK |
| 3 | File arrival trigger sobre `kc_raw/_inbox/` (Volume administrado) con un job serverless | OK. El job arrancó unos 2 minutos después de la llegada del archivo. **El primer archivo después de crear el job no dispara nada**: queda como línea base |
| 4 | Service principal `kc-lab-publisher` y secreto OAuth M2M creados a nivel de workspace, sin consola de cuenta | OK |
| 5 | GitHub Actions (runner de GitHub) autenticado con el SP vía OAuth M2M; escritura en el Volume; secretos enmascarados en los logs | OK |
| 6 | Databricks Apps | Disponible (confirmado por Luis). Quedan 2 de 3 cupos; ya existe `mlopschatai`. El despliegue real se prueba en la fase 2 |

Consecuencias para el diseño:

- El job se despliega **antes** de la primera publicación.
- El modo `--full` recupera cualquier señal perdida.
- Las señales nunca se sobrescriben: cada una se llama `<repo>__<sha>.json`.

Pendiente en el banco:

- El flujo Vault → SP → PAT.
- Los runners self-hosted.
- La disponibilidad de `actions/checkout` y `databricks/setup-cli` en GitHub Enterprise.
- El trigger sobre los Volumes del banco.
- npm en CI.

Se entrega un script para correr esas pruebas allá.

#### Resultados de la fase 1 en el laboratorio (2026-11-30)

Se cumplen los 4 criterios de aceptación:

| Criterio | Evidencia |
| --- | --- |
| Un push en el piloto deja docs, manifest y señal en el Volume, y en pocos minutos las filas correctas en las 4 tablas | `publish-docs` (kc-workflows@v1) en los 3 mocks. El job se disparó por `FILE_ARRIVAL` unos 3 minutos después y dejó 3 repos, 9 modelos, 34 docs y 31 aristas, con salud 100 / 91,6 / 37,5 |
| Reprocesar el mismo `sha` no cambia nada | Al republicar `coaa-mock-completo@b9411ab8` el indexador reportó «sin cambios» y `indexed_at` no se movió |
| Ningún secreto aparece en logs | Client ID y secreto enmascarados (`***`) en los logs de GitHub Actions |
| Un repo con documentación incompleta no rompe el job | `coaa-mock-desordenado` se indexó con sus alertas: JSON inválido, battlefield y estado fuera de catálogo, sin README. `_failed/` quedó vacío |

Ajustes respecto de la guía, ya aplicados:

- `wait_after_last_change_seconds` debe ser al menos 60.
- En serverless no hay `__file__` y `sys.exit(0)` falla el job: la raíz del bundle se pasa con
  `--root ${workspace.file_path}`.
- El battlefield del proyecto solo toma valores del catálogo.

### 5.4 Contrato v1

**Descubrimiento**

- `README.md` en la raíz del repo. Es opcional, pero suma salud.
- Cada subcarpeta directa de `docs/` que contenga al menos uno de estos elementos es un modelo:
  `metadata_model.json`, `lineage/` o `technical/`. Las demás carpetas (por ejemplo `assets/`) y
  los archivos sueltos en `docs/` se ignoran y se reportan.
- `model_id` es el nombre de la carpeta tal cual: único en el repo, sin `/`, con espacios y
  mayúsculas permitidos. Clave lógica: `(repo, model_id)`. Renombrar la carpeta equivale a crear
  un modelo nuevo.

**`docs/<model_id>/metadata_model.json`** (la ficha del modelo). El esquema formal está en
`contract/metadata_model.schema.json`.

| Campo | Tipo | Regla |
| --- | --- | --- |
| `kc_schema` | entero | `1`. Si falta, el archivo se trata como formato heredado y se lee igual |
| `project` | texto | Nombre legible del proyecto |
| `battlefield` | enum | `an_bminor`, `an_bmayor`, `an_riesgo`, `an_tesore`, `an_coaam` |
| `model_name` | texto | Nombre legible del modelo |
| `description` | texto | Propósito en una o dos frases |
| `status` | enum | `desarrollo`, `produccion`, `retirado` |
| `version` | texto | Se recomienda semver |
| `model_type` | texto | Por ejemplo `clasificacion`, `regresion`, `clustering`, `series_tiempo` |
| `algorithm`, `framework`, `target`, `frequency` | texto | Opcionales |
| `owner` | texto | Equipo o persona |
| `features` | lista de textos | Opcional |
| `metrics` | objeto `{nombre: número}` | Los valores deben ser números, no textos |
| `trained_at` | fecha ISO-8601 | Opcional |
| `mlflow` | `{registered_model, version}` o `null` | Opcional |

Obligatorios para v1: `project`, `battlefield`, `model_name` y `status`. El indexador no falla
si falta alguno o si un valor está fuera del enum: lo registra como alerta. Las claves
desconocidas se guardan en `extra_json`. Un JSON inválido deja el modelo registrado como "ficha
ilegible".

**`docs/<model_id>/lineage/lineage.md`** (un único archivo con secciones). Lleva un front matter
legible por máquina y, en el cuerpo, las secciones por fase y el Mermaid, que la App muestra tal
cual:

```yaml
---
kc_schema: 1
steps:
  - phase: build_universe
    inputs: [catalogo.schema.tabla_x, catalogo.schema.tabla_y]
    output: catalogo.schema.universo
  - phase: make_dataset
    inputs: [catalogo.schema.universo, catalogo.schema.tabla_z]
    output: catalogo.schema.dataset
  - phase: make_features
    inputs: [catalogo.schema.dataset]
    output: catalogo.schema.features
  - phase: process_model
    inputs: [catalogo.schema.features]
    output: catalogo.schema.rs_resultado   # tabla de resultado de la inferencia
---
```

- Las fases canónicas son `build_universe`, `make_dataset`, `make_features` y `process_model`.
  Si falta una, o si no hay salida de `process_model`, se registra una alerta.
- Las tablas usan nombre completo `catalogo.schema.tabla`. Si no lo tienen, se registra una
  alerta.
- Si no hay front matter (formato heredado), las aristas se infieren del Mermaid y de las
  secciones, y se marcan con `confidence = inferido`.
- Si `lineage/` tiene más de un `.md`, se usa `lineage.md` y se registra una alerta.

**`docs/<model_id>/technical/*.md`.** Es la salida de Sphinx en markdown. Se indexan todos los
archivos y `index.md` va primero. Si un enlace relativo apunta a un archivo no publicado, la
documentación técnica queda como "incompleta".

**Proyecto (repo).** `project`, `battlefield` y `owner` se derivan del valor mayoritario en sus
modelos; si hay discrepancia, se registra una alerta. La descripción sale del `manifest.json`
(descripción del repo en GitHub) o, si no está, del primer párrafo del README.

**Salud de documentación**

- Por modelo: 45 si la ficha es legible, más 35 si tiene linaje, más 20 si la doc técnica está
  completa (10 si está incompleta).
- Por proyecto: `0.25 × README + 0.75 × promedio de sus modelos`.
- Un proyecto queda desactualizado después de 90 días sin publicar.

**Ingesta.** El `manifest.json` es el de la guía (§4). El Volume se organiza así:
`kc_raw/<repo>/<sha>/{README.md, docs/**, manifest.json}`, la señal va en
`kc_raw/_inbox/<repo>__<sha>.json`, y el job mueve cada señal a `_processed/` o a `_failed/`
(ADR-001).

**Tablas Delta en `<catalog>.<schema>`.** Detalle del DDL en la fase 1.

- `kc_repos`: un registro por repo, con datos derivados, salud, `alerts_json` y `last_sha`.
- `kc_models`: un registro por `(repo, model_id)`, con los campos de la ficha, `metrics_json`,
  `extra_json`, `lineage_source`, salud y `alerts_json`.
- `kc_docs`: un registro por `(repo, path)`, con `doc_type` (`readme`, `metadata`, `lineage`,
  `technical`), `model_id`, `content`, `content_sha` y `size_bytes`.
- `kc_lineage_edges`: un registro por arista, con `repo`, `model_id`, `phase`, `src_table`,
  `dst_table`, `is_final_output` y `confidence` (`declarado` o `inferido`). Reemplaza a
  `kc_table_usage` de la guía y permite el linaje del modelo, del proyecto, el global y el
  inverso.

## 6. Propuesta

### 6.1 Producto (acordado 2026-11-29)

**Usos**, todos válidos:

1. Analista o científico de datos: qué hace un modelo, qué tablas usa y cómo son sus funciones.
2. Líder o gobierno de datos: qué hay en producción por battlefield y qué está mal documentado.
3. Ingeniería de datos: qué modelos se afectan si cambia una tabla (linaje inverso).

**Pantallas**

- **Proyectos (inicio).** Cards de proyecto, con filtros por los 5 battlefields y por estado, y búsqueda. La vista **Modelos** es una tabla de todos los modelos.
- **Linaje global.** Grafo de tablas de todos los proyectos, con vista resumida (fuente → resultado) o detallada (con tablas intermedias), filtro por battlefield y selección que resalta lo que está aguas arriba y aguas abajo.
  Indicadores arriba (proyectos, modelos, en producción, salud media). Filtros por
  battlefield, estado y owner, y búsqueda.
- **Proyecto.** README, tarjetas de modelos y botón al repo.
- **Modelo.** Pestañas Ficha (`metadata_model.json`), Linaje (Mermaid y tabla por fase) y Técnica
  (índice de los `.md` de Sphinx). Cada pestaña tiene URL compartible.

**Reglas de datos**

- `project` y `battlefield` del repo se toman del valor mayoritario en sus modelos. Si hay
  discrepancia, se muestra una alerta.
- El estado del proyecto es "producción" si al menos un modelo lo está.
- Un proyecto se marca como desactualizado a los **90 días** sin publicar. El umbral es
  configurable.
- Si falta algo, se muestra un estado vacío con aviso, nunca un error.

### 6.2 Stack de la App (acordado, ADR-002)

**FastAPI + React**, con el frontend compilado en CI y servido como archivos
estáticos por el mismo FastAPI. Son una sola App y un solo proceso, y no se ejecuta npm en
runtime.

- La API (`/api/...`) es la capa de datos y solo consulta Delta.
- Sustento: la App es navegación de documentación, con rutas compartibles, Mermaid nativo,
  markdown y búsqueda. Ahí React rinde mucho mejor que Streamlit, que re-ejecuta todo el script en
  cada interacción.
- Costo: dos lenguajes y un paso de build.
- El banco tiene acceso a npm (confirmado 2026-11-29).

Se sigue la arquitectura de la guía (secciones 2, 5, 6, 7 y 8):

- **Publicación:** `kc-workflows` aporta un workflow reutilizable y la acción `databricks-auth`.
  Cada repo `coaa-*` lleva un workflow mínimo que los invoca.
- **Indexado:** el paquete `kc_indexer` tiene funciones puras con pruebas y un punto de entrada
  delgado. Es un job de Databricks con file arrival trigger y un modo `--full`.
- **App:** `kc_app` es una Databricks App de solo lectura. La capa `data.py` está separada de la UI.
- Todo se despliega con un bundle de Databricks Asset Bundles.

El diseño detallado de cada pieza se escribe en este RFC al empezar su fase. No se diseña por
adelantado lo que depende del contrato.

### 6.3 Diseño de la fase 2: App y despliegue (2026-11-30)

**Alcance.** Pantalla Proyectos (cards, indicadores, tiles de battlefield, filtros por estado y
"con alertas", búsqueda) y vista Modelos (tabla). Es la maqueta aprobada, tema claro. La card de
proyecto abre el repo en GitHub hasta que exista la página de proyecto (fase 3). Linaje global,
proyecto y modelo quedan para las fases 3 y 4. No hay tema oscuro (YAGNI).

**Estructura.**

```
app/                     # source_code_path de la App: solo lo que corre en Databricks
  kc_app/main.py         # FastAPI: /api/catalogo, /api/salud y los estáticos
  kc_app/data.py         # capa de datos: SQL al warehouse + armado puro del catálogo
  requirements.txt
  static/                # build de Vite (no se versiona, lo genera CI o tools/build_app.sh)
frontend/                # React + TypeScript + Vite (node_modules fuera de la App)
```

**API.** Un solo endpoint de lectura, `GET /api/catalogo`, que devuelve
`{repos, models, stale_days, generated_at}`. Son unas decenas de repos y unos cientos de modelos,
así que filtros y búsqueda se hacen en el navegador. Las rutas de la fase 3 suman endpoints de
detalle (`/api/repos/{repo}`, documentos) sin cambiar este.

- `data.py` consulta `kc_repos` y `kc_models` sin `content` ni JSON pesados. Usa la Statement
  Execution API del SDK de Databricks (ya viene en el runtime de Apps) con parámetros, sin
  `databricks-sql-connector`.
- El armado es una función pura (`build_catalog`) con pruebas: tipos, JSON de métricas y alertas,
  estado del proyecto (producción si al menos un modelo lo está), días desde la publicación y
  marca de desactualizado (`KC_STALE_DAYS`, 90 por defecto).
- Caché en memoria de 120 s. El índice cambia con minutos de latencia, así que no hace falta más.
- Se registra en el log el usuario (`X-Forwarded-Email`) y la ruta de cada llamada a la API, sin
  contenido.

**Seguridad.** La App corre con su service principal (autorización de app, no on-behalf-of). El
SP tiene `SELECT` sobre las tablas (`sql/grants.sql`) y `CAN_USE` sobre el warehouse, que se
declara como recurso en el bundle. El equipo recibe `CAN_USE` sobre la App. No accede al Volume
(ADR-001). Las fuentes se empaquetan con la App (`@fontsource`), sin CDN.

**Despliegue.** El bundle suma `resources/kc_app.app.yml`, con el nombre en una variable
(`app_name`, máximo 30 caracteres), el warehouse por `lookup` y catálogo y schema inyectados como
variables de entorno en `config`. El build del frontend corre antes de `bundle deploy`
(`tools/build_app.sh`). En el banco lo hace el CI.

**Despliegue a todos los repos.** `tools/rollout.sh <org>` lista los repos `coaa-*` y abre un PR
con el workflow mínimo en los que no lo tienen (nunca push a main). Al final cruza la lista con
`kc_repos` y reporta cada repo como publicado, con PR abierto o pendiente. Por defecto solo
reporta; los PR se abren con `--abrir-prs`.

**Criterios de aceptación (guía §9, fase 2).**

- El dashboard desplegado en el laboratorio lista los 3 repos publicados con sus datos clave, y
  los filtros y la búsqueda funcionan.
- `tools/rollout.sh` reporta cada repo `coaa-*` como publicado o pendiente.
- Pruebas de `build_catalog` en verde. Un usuario sin permisos sobre las tablas entra a la App y
  ve los datos.

#### Resultados de la fase 2 en el laboratorio (2026-11-30)

- App `kc-lsanchezph` desplegada con el bundle (`bundle deploy` + `bundle run kc_app`).
  `/api/catalogo` devuelve 3 repos y 9 modelos, con la misma salud que el índice (100 / 91,6 /
  37,5). La consulta en caliente tarda unos 4 s.
- Los datos los lee el service principal de la App, no el usuario. Los recursos del bundle le
  dieron solo `SELECT` sobre `kc_repos` y `kc_models` y `USE_SCHEMA`; no tiene permisos sobre
  `kc_docs` ni el Volume. Por eso `sql/grants.sql` §3 queda solo para el caso en que un
  administrador otorgue los permisos.
- El log registra `acceso user=<email> path=/api/catalogo`.
- `tools/rollout.sh luxitoppsai`: 3 repos publicados y 1 pendiente (`coaa-mock-sinworkflow`, un
  mock creado para esta prueba). Con `--abrir-prs` se abrió el PR #1 con el workflow mínimo y el
  reporte lo marcó como "PR abierto". El PR queda sin fusionar.
- 12 pruebas en verde (8 del indexador y 4 de `build_catalog`).
- Aprendizajes:
  - El primer despliegue de una App nueva puede fallar con "No command to run", porque el cómputo
    arranca antes de recibir `config.command`. `bundle run` reintenta y queda bien.
  - Con un 404, `gh api` escribe el cuerpo del error en stdout, así que hay que mirar el código de
    salida.
- Pendiente para el banco: el target con `run_as` y `permissions` (el grupo del equipo con
  `CAN_USE`), el build del frontend en CI y correr `rollout.sh` sobre la organización real.

Fase 2 aprobada por Luis el 2026-11-30.

### 6.4 Diseño de la fase 3: proyecto, modelo y linaje (2026-11-30)

**Alcance.** Página de proyecto, página de modelo y **linaje global**. El linaje global se adelanta
de la fase 4 porque usa el mismo grafo que el linaje del modelo. Todo sigue la maqueta aprobada.
La salud de documentación como pantalla propia, la búsqueda global y el refresco bajo demanda
siguen en la fase 4.

**Rutas compartibles** (hash, sin servidor de rutas):

| Ruta | Pantalla |
| --- | --- |
| `#/p/<repo>[/modelos\|linaje\|readme]` | Proyecto: cabecera, indicadores, alertas y pestañas Modelos (cards), Linaje del proyecto y README |
| `#/p/<repo>/m/<modelo>[/ficha\|linaje\|tecnica[/<archivo>]]` | Modelo: selector de modelos del proyecto y pestañas Ficha, Linaje y Documentación técnica |
| `#/linaje[?sel=<tabla>&det=1&bf=<battlefield>]` | Linaje global: vista resumida (fuentes → resultado) o detallada, filtro por battlefield, búsqueda y selección |

Las cards de proyecto y las filas de la tabla de modelos llevan a estas páginas. El botón «Abrir
repo» lleva a GitHub.

**API** (de solo lectura, con caché de 120 s por clave):

- `/api/catalogo` suma a cada modelo su descripción, sus features, los campos conocidos fuera de
  columnas (`target`, `frequency`, `trained_at`, `mlflow`) y los campos fuera del contrato.
- `/api/linaje` devuelve todas las aristas de `kc_lineage_edges`. Hay unos miles como mucho con
  60 repos, así que se mandan en una sola respuesta.
- `/api/repos/{repo}/docs` devuelve la lista de documentos (ruta, modelo, tipo y tamaño), sin
  contenido.
- `/api/doc?repo=&path=` devuelve el contenido de un documento. Las consultas van con parámetros
  de la Statement Execution API, nunca concatenando texto.
- Al SP de la App se le suma `SELECT` sobre `kc_docs` y `kc_lineage_edges` como recursos del
  bundle.

**Linaje.** El grafo usa el algoritmo de la maqueta: capas por profundidad, orden por baricentro y
selección que resalta lo que está aguas arriba y aguas abajo, con el panel de quién escribe y quién
consume cada tabla.

- El tipo de nodo (fuente, intermedia o resultado) y el color del battlefield se calculan con
  todas las aristas, así una tabla se ve igual en cualquier vista.
- Si un linaje no declara su tabla de salida, se dibuja un nodo «salida no declarada» del modelo
  en lugar de perder las aristas.
- La pestaña Linaje del modelo muestra el grafo, una tabla por fase y el `lineage.md` original
  renderizado con su Mermaid. El original importa cuando la confianza es «inferido».

**Markdown.** Se usa `react-markdown` con GFM, que no admite HTML crudo y por eso es seguro por
construcción. Los bloques `mermaid` se dibujan con Mermaid empaquetado en la App (`securityLevel:
strict`), que se carga solo cuando hace falta.

- Los enlaces relativos a otro `.md` publicado del repo se convierten en rutas de la App. Si el
  destino no está publicado, se muestra tachado con «no publicado».
- Los enlaces externos se abren en otra pestaña.
- Las imágenes se omiten con un aviso, porque la App no lee el Volume (ADR-001).

**Pruebas.** En Python, el armado de modelos y aristas. En el frontend, con Vitest, el grafo
(vista resumida y detallada, salida no declarada, aguas arriba y abajo) y la resolución de enlaces
relativos.

**Criterios de aceptación (guía §9, fase 3).**

- Desde el dashboard, un clic lleva al proyecto y de ahí a cada documento de cada modelo.
- Los enlaces directos se pueden compartir: abrir la URL lleva a la misma pantalla.
- Un modelo sin linaje, sin ficha o sin documentación técnica muestra un aviso y no un error. Lo
  prueban los modelos del mock desordenado.
- El linaje global muestra las dependencias entre proyectos y la selección resalta lo que está
  aguas arriba y aguas abajo.

#### Resultados de la fase 3 en el laboratorio (2026-11-30)

- Desplegado en la misma App. Se pueden recorrer los proyectos, la página del proyecto (Modelos,
  Linaje, README) y cada modelo (Ficha, Linaje con grafo, tabla por fase y Mermaid original, y
  Documentación técnica con navegación entre archivos). Revisado con capturas contra los 3 mocks.
- Las rutas se pueden compartir, incluidos los modelos con espacios en el nombre
  (`#/p/coaa-mock-desordenado/m/Modelo%20Cobranza%20Temprana/ficha`).
- Estados vacíos verificados:
  - El modelo con JSON inválido muestra un aviso en la ficha.
  - Los modelos sin documentación técnica muestran «no tiene documentación técnica publicada».
  - El linaje sin salida declarada se dibuja con un nodo «salida no declarada».
  - Un documento que no existe responde 404 y la UI muestra el aviso.
- El SP de la App quedó con `SELECT` sobre las cuatro tablas y nada sobre el Volume.
  `/api/doc` con un intento de inyección en `repo` devuelve 404, porque las consultas van con
  parámetros.
- Pruebas: 14 en Python y 8 en el frontend (Vitest).
- Ajuste a la decisión: en el linaje inferido, la tabla por fase no repite la salida final en
  cada fase. Muestra «no declarada (el linaje inferido solo conoce la salida final)».
- Aprendizajes:
  - Mermaid 12 limita a 120 px el `div` de cada etiqueta y recorta los nombres largos sin
    espacios. Se corrige con CSS.
  - El patrón `src/**` de `sync.include` del bundle también captura las carpetas `src/` de
    `frontend/node_modules` (se subieron 911 archivos de más). Solo se incluye `app/static/**`.

Fase 3 aprobada por Luis el 2026-11-30.

### 6.5 Diseño de la fase 4: salud, búsqueda y refresco (2026-11-30)

**Preguntas de gobierno que debe responder.** Salen de los usos de §6.1 y Luis las valida al
cerrar la fase.

| # | Pregunta | Dónde se responde |
| --- | --- | --- |
| G1 | ¿Qué modelos hay en producción en cada battlefield y cuáles tienen la documentación incompleta? | Salud: tabla por battlefield y lista «qué arreglar primero» |
| G2 | ¿Qué repos llevan más de 90 días sin publicar, no tienen README o tienen alertas? | Salud: lista de repos con problemas |
| G3 | ¿Qué modelos se afectan si cambia la tabla X? | Linaje global (fase 3) y búsqueda de la tabla en los documentos |
| G4 | ¿Dónde se documenta la variable o la función Y? | Búsqueda global |

**Salud de la documentación (`#/salud[?bf=]`).** No necesita API nueva: todo sale del catálogo.

- Indicadores: salud media, modelos con ficha válida, con linaje (y cuántos declarados), con
  documentación técnica completa, y repos desactualizados.
- Tabla por battlefield: proyectos, modelos, en producción, salud media y cuántos modelos sin
  ficha, sin linaje y sin documentación técnica. Al hacer clic se filtra la pantalla.
- «Qué arreglar primero»: los modelos con salud menor a 100, primero los de producción y después
  por salud ascendente, con lo que les falta y un enlace a su página.
- Repos con problemas: desactualizados, sin README o con alertas propias del repo.
- El resumen es una función pura (`health.ts`) con pruebas.

**Búsqueda global (`#/buscar?q=`).**

- `GET /api/buscar?q=` busca en el contenido y la ruta de `kc_docs` con
  `instr(lower(content), lower(:q))`, con el texto como parámetro y sin comodines de `LIKE` que
  escapar. Exige al menos 3 caracteres y devuelve hasta 200 documentos.
- Python arma los resultados (función pura `build_hits`): número de apariciones, un fragmento de
  unos 160 caracteres alrededor de la primera y la ruta en la App. Se ordenan por apariciones.
- La UI muestra arriba los proyectos y modelos cuyo nombre coincide (del catálogo) y debajo los
  documentos con el término resaltado. Cada resultado lleva a su pantalla.
- No hay índice de texto ni búsqueda semántica: con unos cientos de documentos, un recorrido en
  el warehouse basta (§7: sin LLM). Si la latencia molesta con el volumen real, se reconsidera.

**Refresco bajo demanda.** `POST /api/refrescar` vacía la caché de la App y la página vuelve a
leer el índice. Es el botón «Actualizar ahora» de la barra lateral, junto a la hora de lectura. No
reindexa: eso sigue a cargo del job (push) o de `tools/reindexar.sh`. Así el SP de la App no
necesita permisos sobre el job.

**Criterios de aceptación (guía §9, fase 4).** G1 a G4 se responden con los datos del laboratorio
y Luis confirma que son sus preguntas. Hay pruebas de `build_hits` y del resumen de salud.

#### Resultados de la fase 4 en el laboratorio (2026-11-30)

Las preguntas de gobierno, respondidas con los datos del laboratorio:

- **G1** (`#/salud`):
  - `an_bminor` tiene 6 modelos, 3 en producción, y una salud media de 96%.
  - El único modelo en producción con documentación incompleta es `propension_seguros_lr` (65%,
    sin linaje). Encabeza «qué arreglar primero».
  - Los 3 modelos de `coaa-mock-desordenado` quedan en «sin asignar», porque ningún modelo declara
    un battlefield válido.
- **G2** (`#/salud`): ningún repo está desactualizado. `coaa-mock-desordenado` no tiene README y
  publica carpetas en `docs/` que no son modelos.
- **G3**:
  - `#/buscar?q=hm_trx_mensual` encuentra 5 documentos de linaje de 2 proyectos.
  - En `#/linaje` la misma tabla muestra los modelos que la consumen y lo que tiene aguas abajo.
- **G4**: `#/buscar?q=antiguedad_meses` lleva a la ficha de `rf_fuga_pyme`, donde aparece como
  feature. `process_model` aparece en 13 documentos, entre linaje y documentación técnica.

Más resultados:

- El botón «Actualizar ahora» vacía la caché y la página vuelve a leer el índice.
- Pruebas: 16 en Python (2 nuevas de `build_hits`) y 11 en Vitest (3 nuevas del resumen de salud
  y las rutas).
- La búsqueda exige al menos 3 caracteres y responde 400 si no los tiene. Un intento de inyección
  no encuentra nada, porque el texto va como parámetro.
- Pendiente: Luis confirma que G1 a G4 son sus preguntas de gobierno o agrega las que falten.

## 7. ¿Agente LLM?

No. Publicar, indexar y mostrar documentación son procesos deterministas. La búsqueda global de la
fase 4 se evalúa en su momento y se registra como ADR si cambia algo.

## 8. Riesgos y mitigaciones

| Riesgo | Mitigación |
| --- | --- |
| Los mocks no reflejan los repos reales | Validar cada mock con Luis. Indexador tolerante: lo que falta se marca, no rompe |
| No se pueden probar los supuestos de infraestructura desde aquí | Scripts de prueba que Luis ejecuta en el banco (fase 0.3) |
| La carpeta del repo queda vacía unos segundos mientras se publica (`fs rm -r` antes de copiar) | Diseñar la publicación sin esa ventana, en la fase 1 |
| Límites del file arrival trigger | Señales en una carpeta plana. Plan B: job programado que compara `sha` |
| Acciones de GitHub (`checkout`, `setup-cli`) no disponibles en el GitHub del banco | Validar en la fase 0.3. Plan B: copias internas |

## 9. Plan de entrega

Una fase a la vez. No se pasa a la siguiente sin que se cumplan sus criterios y sin la
aprobación de Luis.

| Fase | Entregable |
| --- | --- |
| **0. Descubrimiento y contrato** | 0.1 esqueleto y RFC · 0.2 mocks e informe de brechas · 0.3 pruebas de supuestos en el banco · 0.4 contrato v1 cerrado |
| 1. Ingesta de punta a punta | DDL, `GRANT`, bundle, `databricks-auth`, workflows, `kc_indexer` con pruebas |
| 2. Dashboard y despliegue | Dashboard y PRs del workflow mínimo en todos los `coaa-*` (diseño en §6.3) |
| 3. Proyecto y modelo | README, pestañas por modelo, Mermaid, estados vacíos y linaje global (diseño en §6.4) |
| 4. Mejoras | Salud de documentación, búsqueda global, refresco bajo demanda (el linaje inverso ya está en el panel del grafo) |

## 10. Criterios de aceptación

Los criterios de cada fase son los de la sección 9 de la guía. Para la fase 0:

- [ ] Los repos mock están validados por Luis como representativos.
- [ ] El informe de brechas está aprobado.
- [ ] El contrato `kc_schema: 1` está cerrado y tiene ejemplos.
- [ ] Están definidos los valores `<catalog>`, `<schema>`, `<org>`, el host y las etiquetas del
      runner, o se registró explícitamente que quedan como variables.
- [ ] Los supuestos de infraestructura están validados o tienen un plan B registrado.

## 11. Preguntas abiertas

1. ~~¿Cómo son los repos reales?~~ Respondida en §5.1.
2. ~~¿Dónde viven los mocks?~~ Decisión: repos propios privados `coaa-mock-*` en `luxitoppsai`.
3. ~~¿Hay workspace propio?~~ Databricks Free Edition como laboratorio (ver §5.3).
4. Valores reales del entorno, o dejarlos como variables.
5. ~~Battlefield~~ Va en `metadata_model.json` (§5.4).
6. ~~Un solo modelo~~ Sí, igual tiene su carpeta `docs/<modelo>/`.
7. ~~Linaje~~ Un `lineage.md` con secciones y Mermaid, más el front matter `steps` del contrato v1.
8. ~~Estado~~ `status` en `metadata_model.json`.
9. ¿El Mermaid heredado muestra las tablas intermedias? Sin respuesta: se asume que no, y el
   indexador infiere con menor confianza. Hay que actualizar la skill de autodocumentación para
   que emita `steps`.
