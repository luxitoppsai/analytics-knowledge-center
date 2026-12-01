# Arquitectura técnica: Knowledge Center de Analytics

Este documento explica cómo funciona el sistema de punta a punta: qué pieza hace qué, por dónde
viajan los datos, qué identidad usa cada paso, cómo se despliega y qué pasa cuando algo falla.
La operación diaria está en el [`README`](../README.md).

Contenido:

1. [Vista general](#1-vista-general)
2. [Componentes](#2-componentes)
3. [Flujo de publicación e indexado](#3-flujo-de-publicación-e-indexado)
4. [Almacenamiento: Volume y tablas Delta](#4-almacenamiento-volume-y-tablas-delta)
5. [Contrato de documentación (`kc_schema 1`)](#5-contrato-de-documentación-kc_schema-1)
6. [El indexador por dentro](#6-el-indexador-por-dentro)
7. [La App por dentro](#7-la-app-por-dentro)
8. [Seguridad e identidades](#8-seguridad-e-identidades)
9. [Despliegue y entornos](#9-despliegue-y-entornos)
10. [Fallos, recuperación y observabilidad](#10-fallos-recuperación-y-observabilidad)
11. [Límites y escala](#11-límites-y-escala)

---

## 1. Vista general

La documentación vive en cada repo `coaa-*`, y el Knowledge Center guarda un reflejo de solo
lectura. Ese reflejo se actualiza solo con cada push a `main`. Ni el job ni la App hablan con
GitHub: el único puente es un Volume de Unity Catalog.

![Arquitectura de referencia](arquitectura.png)

Hay dos versiones del diagrama, cada una con una fuente HTML autocontenida (1920×1080). Las imágenes
son capturas a 2x de esos archivos:

- **Referencia técnica** ([`arquitectura.png`](arquitectura.png), fuente
  [`arquitectura.html`](arquitectura.html)). Muestra límites, servicios, identidades y conectores
  con su leyenda.
- **Resumen para presentaciones** ([`arquitectura-resumen.png`](arquitectura-resumen.png), fuente
  [`arquitectura-resumen.html`](arquitectura-resumen.html)). Muestra los mismos siete pasos con logos
  de cada tecnología.

**En una frase:** un push a `main` en un repo `coaa-*` copia `README.md` y `docs/` al Volume.
Unos 2 o 3 minutos después, un job convierte esos archivos en cuatro tablas Delta, y la App las
consulta para mostrar proyectos, modelos, documentos y linaje.

---

## 2. Componentes

| Componente | Dónde vive | Tecnología | Responsabilidad |
| --- | --- | --- | --- |
| Workflow mínimo | `.github/workflows/publish-docs.yml` en cada repo `coaa-*` | GitHub Actions | Se dispara con un push a `main` que toca `docs/**` o `README.md` y llama al workflow reutilizable |
| Workflow reutilizable | Repo `kc-workflows`, tag `v1` | GitHub Actions + Databricks CLI | Arma `manifest.json`, copia el snapshot al Volume y escribe la señal |
| Volume `kc_raw` | `<catalog>.<schema>.kc_raw` | Unity Catalog Volume (managed) | Buzón entre GitHub y Databricks: snapshots y señales |
| Job `kc-indexer` | Bundle: `resources/kc_indexer.job.yml`, código en `src/kc_indexer/` | Job serverless (`spark_python_task`) | Lee señales, valida el contrato, arma registros y hace un MERGE en Delta |
| Tablas del índice | `<catalog>.<schema>.kc_*` | Delta | Fuente única para la App: catálogo, contenido y linaje |
| App `kc_app` | Bundle: `resources/kc_app.app.yml`, código en `app/` y `frontend/` | Databricks App: FastAPI (Python 3.11) + React 19 (Vite) | API de solo lectura y UI: proyectos, modelos, linaje, salud y búsqueda |
| Herramientas | `tools/` | bash + Python | Compilar la App, reindexar, desplegar el workflow a los repos, validar el entorno y generar repos de ejemplo para las pruebas |

Código del repo:

```
analytics-knowledge-center/
├── src/kc_indexer/        # Job de indexado
│   ├── contract.py        #   reglas del contrato kc_schema 1 (puras)
│   ├── records.py         #   snapshot → filas de las 4 tablas (puro, determinista)
│   └── main.py            #   E/S: señales, Spark, MERGE, mover señales
├── app/                   # source_code_path de la Databricks App
│   ├── kc_app/main.py     #   FastAPI: endpoints, caché, log de accesos, estáticos
│   ├── kc_app/data.py     #   SQL al warehouse + armado puro (catálogo, linaje, búsqueda)
│   ├── requirements.txt
│   └── static/            #   build del frontend (generado, no versionado)
├── frontend/src/          # React + TypeScript
│   ├── App.tsx            #   layout, barra lateral, enrutado
│   ├── route.ts           #   rutas por hash (compartibles)
│   ├── graph.ts           #   algoritmo del grafo de linaje (puro)
│   ├── links.ts           #   enlaces relativos entre documentos (puro)
│   ├── health.ts          #   resumen de salud (puro)
│   ├── Markdown.tsx       #   markdown seguro + Mermaid local
│   └── *.tsx              #   pantallas: Proyectos, Modelos, Proyecto, Modelo, LinajeGlobal, Salud, Buscar
├── sql/ddl.sql            # tablas (las crea el job, idempotente)
├── sql/grants.sql         # permisos por identidad, para revisión del administrador
├── resources/*.yml        # recursos del bundle: job y App
├── databricks.yml         # bundle: variables y targets
├── contract/              # JSON Schema de metadata_model.json
└── tools/                 # build_app.sh, reindexar.sh, rollout.sh, validar_entorno.sh
```

---

## 3. Flujo de publicación e indexado

```mermaid
sequenceDiagram
  autonumber
  actor Dev as Desarrollador
  participant GH as Repo coaa-*
  participant WF as kc-workflows/publish-docs@v1
  participant V as Volume kc_raw
  participant T as File arrival trigger
  participant J as Job kc-indexer
  participant D as Tablas Delta
  participant A as App kc_app

  Dev->>GH: push a main (cambia docs/** o README.md)
  GH->>WF: workflow_call (volume_root, secrets: inherit)
  WF->>WF: checkout + setup-cli, arma manifest.json (repo, sha, url, published_at, descripción, topics)
  WF->>V: fs mkdir + fs cp -r → kc_raw/repo/sha/{README.md, docs/**, manifest.json}
  WF->>V: fs cp manifest → kc_raw/_inbox/repo__sha.json (SIEMPRE al final)
  V-->>T: archivo nuevo en _inbox/
  Note over T: espera 60 s sin cambios<br/>y al menos 60 s entre disparos
  T->>J: run (max 1 concurrente, el resto en cola)
  J->>D: CREATE TABLE IF NOT EXISTS (ddl.sql)
  J->>V: lee _inbox/*.json y agrupa por repo (gana la señal más reciente)
  loop por cada repo
    J->>D: SELECT last_sha FROM kc_repos
    alt mismo sha y sin --full
      J-->>J: "sin cambios"
    else sha nuevo
      J->>V: lee el snapshot repo/sha/
      J->>J: build_records (contrato, salud, alertas, aristas)
      J->>D: MERGE en las 4 tablas (borra lo que ya no existe en ese repo)
      J->>V: borra los snapshots viejos de ese repo
    end
    J->>V: mueve la señal a _processed/ (o a _failed/ + .error.txt)
  end
  A->>D: SELECT ... (al pedir una pantalla; caché de 120 s)
```

Garantías del flujo:

- **Atomicidad de la publicación.** Cada commit va a una carpeta propia `repo/sha/`, que nunca
  se sobrescribe ni se vacía. La señal se escribe al final, así que el job solo ve snapshots
  completos.
- **Idempotencia.** Reprocesar el mismo `sha` devuelve "sin cambios". Un `--full` reescribe con
  MERGE y deja el mismo resultado.
- **Aislamiento entre repos.** Cada repo se indexa en su propio `try`. El
  `WHEN NOT MATCHED BY SOURCE AND t.repo_name = :repo THEN DELETE` solo borra filas de ese repo.
- **Orden.** Si llegan varias señales del mismo repo, se indexa la de `published_at` más reciente
  y todas se mueven juntas.
- **Concurrencia.** El workflow serializa las publicaciones por repo (`concurrency`) y el job
  corre de a uno (`max_concurrent_runs: 1` con cola).

---

## 4. Almacenamiento: Volume y tablas Delta

### 4.1 Layout del Volume

```
/Volumes/<catalog>/<schema>/kc_raw/
├── coaa-repo-x/
│   └── <sha>/                    # solo queda el snapshot vigente; el job borra los anteriores
│       ├── manifest.json
│       ├── README.md
│       └── docs/
│           └── <model_id>/
│               ├── metadata_model.json
│               ├── lineage/lineage.md
│               └── technical/*.md
├── _inbox/<repo>__<sha>.json      # señales pendientes (copia del manifest)
├── _processed/                   # señales ya indexadas
└── _failed/                      # señales con error + <señal>.error.txt
```

`manifest.json`:

```json
{
  "kc_schema": 1,
  "repo": "coaa-repo-x",
  "sha": "b9411ab8…",
  "ref": "main",
  "url": "https://github.com/<org>/coaa-repo-x",
  "published_at": "2026-11-30T04:44:52Z",
  "description": "Descripción del repo en GitHub",
  "topics": []
}
```

### 4.2 Modelo de datos

```mermaid
erDiagram
  kc_repos ||--o{ kc_models : "repo_name"
  kc_repos ||--o{ kc_docs : "repo_name"
  kc_models ||--o{ kc_docs : "repo_name, model_id"
  kc_models ||--o{ kc_lineage_edges : "repo_name, model_id"

  kc_repos {
    string repo_name PK
    string repo_url
    string project_name "mayoría de sus modelos"
    string battlefield "mayoría, solo valores del catálogo"
    string owner
    string description "manifest o primer párrafo del README"
    array topics
    string last_sha "para la idempotencia"
    timestamp published_at
    timestamp indexed_at
    int n_models
    boolean has_readme
    double doc_health_score "0.25 README + 0.75 promedio de modelos"
    string alerts_json
  }
  kc_models {
    string repo_name PK
    string model_id PK "nombre de la carpeta en docs/"
    string model_name
    string project
    string battlefield
    string status "desarrollo | produccion | retirado"
    string version
    string model_type
    string algorithm
    string framework
    string owner
    string description
    string metrics_json
    string features_json
    string extra_json "target, frequency, trained_at, mlflow y campos fuera del contrato"
    boolean has_model_card
    boolean has_lineage
    string lineage_source "declarado | inferido"
    string tech_status "completa | incompleta | ausente"
    double health "45 ficha + 35 linaje + 20 técnica"
    string alerts_json
    timestamp indexed_at
  }
  kc_docs {
    string repo_name PK
    string path PK "ruta dentro del repo"
    string model_id "nulo para el README"
    string doc_type "readme | metadata | lineage | technical"
    string content "texto completo"
    string content_sha
    bigint size_bytes
    timestamp indexed_at
  }
  kc_lineage_edges {
    string repo_name PK
    string model_id PK
    string phase PK
    string src_table PK
    string dst_table PK "nulo si la fase no declara salida"
    boolean is_final_output
    string confidence "declarado | inferido"
    timestamp indexed_at
  }
```

Las claves son lógicas: Delta no las impone, las garantiza el MERGE. Los campos `*_json` son
texto JSON, para no atar el esquema de la tabla a campos opcionales del contrato.

---

## 5. Contrato de documentación (`kc_schema 1`)

Lo que cada repo `coaa-*` debe publicar. El esquema formal de la ficha está en
[`contract/metadata_model.schema.json`](../contract/metadata_model.schema.json).

```
coaa-repo-x/
├── README.md                         # opcional; suma 25% a la salud del proyecto
└── docs/
    ├── <model_id>/                   # una carpeta por modelo (mínimo 1); el nombre es el model_id
    │   ├── metadata_model.json       # ficha del modelo
    │   ├── lineage/lineage.md        # front matter `steps` + secciones + Mermaid
    │   └── technical/*.md            # salida de Sphinx en markdown (index.md primero)
    └── assets/                       # cualquier otra cosa se ignora y se reporta
```

- **Ficha.** Los campos obligatorios son `project`, `battlefield` (`an_bminor`, `an_bmayor`,
  `an_riesgo`, `an_tesore` o `an_coaam`), `model_name` y `status` (`desarrollo`, `produccion` o
  `retirado`). `metrics` debe ser un objeto de números. Los campos desconocidos se guardan, no
  se pierden.
- **Linaje.** El front matter declara las fases canónicas `build_universe → make_dataset →
  make_features → process_model`, cada una con sus `inputs` y su `output`, y la salida de
  `process_model` es la tabla de resultado. Sin front matter (formato heredado), el indexador
  infiere las aristas del Mermaid o de las secciones y las marca como `inferido`.
- **Tolerancia.** Nada del contrato rompe el job. Lo que falta o está mal se convierte en una
  alerta visible en la App y baja la salud.

---

## 6. El indexador por dentro

```mermaid
flowchart TD
  S["Señales en _inbox/"] --> G{"¿JSON legible<br/>con repo y sha?"}
  G -- no --> F1["_failed/ + .error.txt"]
  G -- sí --> W["Agrupar por repo<br/>(gana published_at más reciente)"]
  FULL["--full: último snapshot<br/>de cada carpeta del Volume"] --> W
  W --> L["Por repo"]
  L --> SHA{"¿last_sha == sha<br/>y sin --full?"}
  SHA -- sí --> NC["sin cambios"]
  SHA -- no --> BR["build_records(snapshot, manifest, now)"]
  subgraph PURE["Lógica pura, con pruebas (contract.py + records.py)"]
    BR --> D1["Descubrir modelos:<br/>subcarpetas de docs/ con ficha, lineage/ o technical/"]
    D1 --> D2["parse_metadata:<br/>JSON, obligatorios, enums, métricas numéricas"]
    D1 --> D3["parse_lineage:<br/>front matter steps → declarado<br/>o Mermaid/secciones → inferido"]
    D1 --> D4["technical_status:<br/>enlaces .md rotos → incompleta"]
    D2 & D3 & D4 --> H["Salud por modelo y por repo<br/>+ alertas + mayorías (project, battlefield, owner)"]
    H --> REC["Filas: repos · models · docs (con contenido) · edges"]
  end
  REC --> M["MERGE por tabla<br/>ON claves con <=> (null-safe)<br/>DELETE lo que ya no existe en ese repo"]
  M --> CL["Borrar snapshots viejos del repo"]
  CL --> OK["_processed/"]
  M -. excepción .-> F2["_failed/ + traceback<br/>(los demás repos siguen)"]
  NC --> OK
```

Detalles que importan:

- **`build_records` es determinista.** El mismo snapshot da las mismas filas, porque los JSON se
  serializan con claves ordenadas. Por eso el MERGE es idempotente y las pruebas pueden comparar
  igualdad.
- **Inferencia del linaje heredado.** El Mermaid registra etiquetas de nodos (incluidas las de
  líneas sin flecha) y aristas `-->`, `-->|fase|` y `&`. Las formas `[(x)]`, `[x]` y `{{x}}` se
  resuelven por fase. Si el Mermaid no muestra tablas intermedias, cada fase se une con la salida
  final y la App lo aclara («no declarada»).
- **Resultado del job.** Termina en verde si todo se indexó. Si un repo falla, lanza un
  `RuntimeError` al final para que el job quede en rojo y alerte, pero ya habrá indexado los
  demás. En serverless no se usa `sys.exit`: hasta `sys.exit(0)` marca el job como fallido.

---

## 7. La App por dentro

### 7.1 Estructura

```mermaid
flowchart LR
  subgraph BROWSER["Navegador"]
    UI["React 19 + TypeScript<br/>rutas por hash · grafo de linaje · markdown"]
    MM["Mermaid<br/>(carga diferida, securityLevel strict)"]
  end
  subgraph APPC["Databricks App (1 proceso uvicorn)"]
    FA["FastAPI kc_app.main<br/>/api/* + estáticos"]
    C["Caché en memoria<br/>120 s por clave"]
    DA["kc_app.data<br/>SQL + armado puro"]
  end
  SE["Statement Execution API<br/>(SDK de Databricks)"]
  WH["SQL warehouse"]
  DT[("kc_* Delta")]

  UI -- "fetch /api/..." --> FA
  UI -.-> MM
  FA --> C --> DA --> SE --> WH --> DT
```

- **Un solo proceso.** `uvicorn kc_app.main:app` sirve la API y el build de Vite (`app/static/`).
  En runtime no corre npm: el frontend llega ya compilado.
- **Datos.** La App usa la Statement Execution API del SDK de Databricks, que ya viene en el
  runtime de Apps. Los valores del usuario van siempre como parámetros con nombre (`:repo`,
  `:path`, `:q`). Si el warehouse estaba detenido, la App espera hasta que arranque.
- **Caché.** Hay un diccionario en memoria con vida de 120 s por clave (catálogo, linaje,
  documentos de un repo, un documento, una búsqueda). `POST /api/refrescar` lo vacía.

### 7.2 API

| Método y ruta | Devuelve | Origen |
| --- | --- | --- |
| `GET /api/salud` | `{ok: true}`, sin tocar el warehouse | — |
| `GET /api/catalogo` | `{repos, models, stale_days, generated_at}`: repos con estado, días desde la publicación, desactualizado y alertas; modelos con la ficha completa | `kc_repos`, `kc_models` |
| `GET /api/linaje` | Todas las aristas `{repo, model, phase, src, dst, final, confidence}` | `kc_lineage_edges` |
| `GET /api/repos/{repo}/docs` | Documentos de un repo, sin contenido | `kc_docs` |
| `GET /api/doc?repo=&path=` | `{path, content, sha}`, o 404 si no está publicado | `kc_docs` |
| `GET /api/buscar?q=` | Hasta 200 documentos que contienen `q` (al menos 3 caracteres), con apariciones y fragmento | `kc_docs` (`instr(lower(...))`) |
| `POST /api/refrescar` | Vacía la caché | — |

Cada llamada a `/api/*` deja en el log `acceso user=<email> path=<ruta>`, sin contenido. El
email viene del encabezado `X-Forwarded-Email`, que pone Databricks Apps.

### 7.3 Pantallas y rutas

| Ruta | Pantalla | Pregunta que responde |
| --- | --- | --- |
| `#/` | Proyectos: indicadores, tiles por battlefield, filtros, cards | ¿Qué proyectos hay y cómo están? |
| `#/modelos` | Tabla de todos los modelos | ¿Qué modelos hay, en qué estado y con qué métrica? |
| `#/p/<repo>[/modelos\|linaje\|readme]` | Proyecto | ¿Qué hace este proyecto y cuáles son sus modelos? |
| `#/p/<repo>/m/<modelo>[/ficha\|linaje\|tecnica[/<archivo>]]` | Modelo | ¿Qué hace, qué tablas usa y cómo son sus funciones? |
| `#/linaje[?sel=&det=1&bf=]` | Linaje global | ¿Qué se afecta si cambia una tabla? |
| `#/salud[?bf=]` | Salud de la documentación | ¿Qué está en producción y mal documentado? ¿Qué repos dejaron de publicar? |
| `#/buscar?q=` | Búsqueda global | ¿Dónde se documenta una tabla, una variable o una función? |

Todas las rutas se pueden compartir: abrir la URL lleva a la misma pantalla con el mismo filtro
o la misma selección.

### 7.4 Grafo de linaje (`graph.ts`)

1. **Tipo de cada tabla**, calculado con *todas* las aristas: es `resultado` si alguna arista
   final la produce, `intermedia` si la produce una fase no final y `fuente` si nadie la produce.
   Un linaje sin salida declarada genera un nodo propio, «salida no declarada».
2. **Aristas a dibujar.** En la vista detallada van todas las fases. En la resumida, por modelo,
   van de las fuentes que no produce ese modelo a su tabla de resultado.
3. **Layout.** La columna de cada nodo es su profundidad (1 + la máxima de sus predecesores),
   con corte de ciclos. Las fuentes se acercan a la primera tabla que alimentan. El orden dentro
   de cada capa sale de cuatro pasadas de baricentro, alternando hacia adelante y hacia atrás.
4. **Selección.** Se resalta lo alcanzable aguas arriba (predecesores) y aguas abajo
   (sucesores). El panel muestra quién escribe y quién consume la tabla, y desde ahí se llega a
   cada modelo.

### 7.5 Renderizado de documentos (`Markdown.tsx`, `links.ts`)

- `react-markdown` con GFM. No admite HTML crudo, así que es seguro por construcción.
- Los bloques ` ```mermaid ` se dibujan con Mermaid empaquetado en la App, que se carga solo si
  hace falta, en modo `strict`.
- Los enlaces relativos se resuelven contra la ruta del documento:
  - si el destino está publicado, el enlace lleva a su pantalla en la App;
  - si no, se muestra tachado con «no publicado»;
  - los externos se abren en otra pestaña y las anclas quedan como texto.
- Las imágenes se omiten con un aviso, porque la App no lee el Volume.

---

## 8. Seguridad e identidades

```mermaid
flowchart LR
  subgraph IDS["Identidades"]
    SP1["SP publicador<br/>(GitHub Actions)"]
    SP2["Identidad del job<br/>kc-indexer (run_as)"]
    SP3["SP de la App<br/>(lo crea Databricks Apps)"]
    TEAM["Equipo<br/>(usuarios SSO)"]
  end
  VOL[("Volume kc_raw")]
  TAB[("Tablas kc_*")]
  WH["SQL warehouse"]
  APP["App kc_app"]

  SP1 -- "READ/WRITE VOLUME" --> VOL
  SP2 -- "READ/WRITE VOLUME" --> VOL
  SP2 -- "CREATE TABLE, MODIFY, SELECT" --> TAB
  SP3 -- "SELECT (4 tablas)" --> TAB
  SP3 -- "CAN_USE" --> WH
  TEAM -- "CAN_USE (solo la App)" --> APP
```

| Identidad | Permisos | Cómo se otorgan |
| --- | --- | --- |
| SP publicador | `USE CATALOG`, `USE SCHEMA`, `READ VOLUME`, `WRITE VOLUME` sobre `kc_raw` | `sql/grants.sql` §1, a cargo del administrador |
| Job `kc-indexer` | Lo anterior más `CREATE TABLE`, `MODIFY` y `SELECT` en el schema | `sql/grants.sql` §2. Corre con la identidad que despliega: en `dev` la persona, en `prod` el service principal de despliegue |
| SP de la App | `SELECT` sobre las 4 tablas y `CAN_USE` sobre el warehouse. **Sin acceso al Volume** | Recursos `uc_securable` y `sql_warehouse` del bundle, que se otorgan al desplegar. `sql/grants.sql` §3 queda para un administrador |
| Equipo | `CAN_USE` sobre la App. Sin permisos directos sobre datos | `permissions` del target `prod` (variable `team_group`) |

Otros controles:

- **Secretos.** Nunca se imprimen ni se versionan, y GitHub los enmascara en los logs.
  - Con OAuth M2M, los secretos (de 90 días) se guardan en GitHub Secrets y se rotan.
  - Con un gestor como Vault que entrega un token de vida corta, no hay secretos que rotar en
    GitHub.
- **Lectura.** La App no escribe en ninguna tabla. Todo el SQL usa parámetros con nombre.
- **Contenido.** No se admite HTML crudo en markdown y Mermaid corre en modo `strict`. Las
  fuentes van empaquetadas (sin CDN) y no se muestran imágenes externas.
- **Auditoría.** El log de la App registra el usuario y la ruta de cada llamada a la API.

---

## 9. Despliegue y entornos

Todo lo de Databricks es código del bundle (`databricks.yml` + `resources/`):

| Recurso | Clave | Notas |
| --- | --- | --- |
| Job | `kc_indexer` | Trigger `file_arrival` sobre `_inbox/`, con 60 s de espera y 60 s entre disparos, `max_concurrent_runs: 1` y cola. Serverless con `environment_version: 2` y `pyyaml` |
| App | `kc_app` | `source_code_path: ../app`. `config.command`: uvicorn. Variables de entorno: `DATABRICKS_WAREHOUSE_ID` (del recurso), `KC_CATALOG`, `KC_SCHEMA` y `KC_STALE_DAYS` |

| | `dev` (por defecto) | `prod` |
| --- | --- | --- |
| Quién despliega | Una persona, con su perfil del CLI | El service principal de despliegue, por ejemplo desde CI |
| Carpeta del bundle | `/Workspace/Users/<persona>/.bundle/...` | `/Workspace/Users/<service principal>/.bundle/...` (`mode: production`) |
| Identidad del job | La persona | El service principal |
| Acceso a la App | Solo quien despliega | Grupo `team_group` con `CAN_USE` |
| `app_name` | `kc-<usuario>` por defecto | Nombre estable, definido en la variable |

| Variable | Obligatoria | Descripción |
| --- | --- | --- |
| `catalog` | Sí | Catálogo de Unity Catalog del índice |
| `schema` | No (`knowledge_center`) | Schema con el Volume `kc_raw` y las tablas `kc_*` |
| `warehouse_id` | Sí | SQL warehouse de la App |
| `app_name` | En `prod` | Nombre de la App: minúsculas, números y guiones, máximo 30 caracteres |
| `team_group` | En `prod` | Grupo de usuarios con acceso a la App |

Los valores de cada entorno no se versionan: se pasan con `--var` o se guardan en
`.databricks/bundle/<target>/variable-overrides.json`.

```mermaid
flowchart LR
  A["tools/build_app.sh<br/>npm ci + vite build → app/static"] --> B["databricks bundle validate --strict"]
  B --> C["databricks bundle deploy -t target<br/>sube archivos, crea o actualiza job y App,<br/>otorga los recursos al SP de la App"]
  C --> D["databricks bundle run kc_app -t target<br/>despliega el código y arranca la App"]
```

`sync.include` solo agrega `app/static/**`, que está en `.gitignore`; lo versionado ya se
sincroniza. No conviene poner patrones como `src/**`, porque también capturan las carpetas `src/`
de `node_modules`.

---

## 10. Fallos, recuperación y observabilidad

| Qué pasa | Qué se ve | Qué hacer |
| --- | --- | --- |
| Falla el workflow (credenciales, red) | Ejecución en rojo en Actions; nada llega al Volume | Revisar secretos o Vault y relanzar con `workflow_dispatch` |
| Señal ilegible | `_failed/<señal>` + `.error.txt`; job en rojo | Corregir y volver a publicar |
| Un repo rompe el indexador | Ese repo va a `_failed/` con su traceback; los demás se indexan | Revisar el error y, tras el arreglo, `tools/reindexar.sh` |
| Documentación incompleta o mal formada | No es un fallo: hay alertas en la App y baja la salud | El dueño del repo corrige su documentación |
| Se perdió una señal, o cambió la lógica del indexador | Datos viejos en la App | `tools/reindexar.sh <target>`: corre el job con `--full` |
| El primer archivo tras crear el job no dispara | Sin ejecuciones | El trigger toma una línea base: desplegar antes de la primera publicación, o correr `--full` |
| El primer despliegue de una App nueva dice "No command to run" | Despliegue en FAILED seguido de uno exitoso | Nada: `bundle run` reintenta solo |
| La App no responde | 502 / error en la UI | `databricks apps logs <app>`; en Free Edition la App se apaga a las 24 h: `bundle run kc_app` |
| Un repo `coaa-*` no aparece | Falta en el dashboard | `tools/rollout.sh <org>` dice si está publicado, sin publicar, con PR abierto o pendiente |

Dónde mirar:

- Ejecuciones del job: UI de Jobs o `databricks jobs list-runs`.
- Señales: `_processed/` y `_failed/` en el Volume.
- Logs de la App: `databricks apps logs <app>`, con los accesos por usuario.
- Estado de la publicación por repo: `tools/rollout.sh`.

---

## 11. Límites y escala

- **Volumen previsto:** unos 60 repos, con algunos cientos de modelos y documentos.
  - El catálogo y el linaje se mandan completos en una sola respuesta, y los filtros corren en el
    navegador.
  - La búsqueda recorre `kc_docs` con `instr` en el warehouse, sin índice de texto.
  - Si el volumen crece un orden de magnitud: paginar el catálogo y evaluar Vector Search o un
    índice para la búsqueda.
- **Latencia de actualización:** unos 2 o 3 minutos desde el push. Es la espera del trigger más
  la ejecución serverless. La caché de la App suma hasta 120 s, y «Actualizar ahora» la evita.
- **Warehouse:** si estaba detenido, la primera consulta tarda lo que tarde en arrancar. La App
  espera sin dar error.
- **Databricks Free Edition (si se usa para pruebas):** 3 Apps como máximo (se apagan a las
  24 h), 5 tareas de job concurrentes y un warehouse 2X-Small.

