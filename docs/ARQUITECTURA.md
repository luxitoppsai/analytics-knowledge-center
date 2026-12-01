# Arquitectura técnica: Knowledge Center de Analytics

Este documento explica cómo funciona el sistema de punta a punta: qué pieza hace qué, por dónde
viajan los datos, qué identidad usa cada paso, cómo se despliega y qué pasa cuando algo falla.
La operación diaria está en el [`README`](../README.md).

Contenido:

1. [Vista general](#1-vista-general)
2. [Componentes](#2-componentes)
3. [Flujo de armado y despliegue](#3-flujo-de-armado-y-despliegue)
4. [Contrato de documentación (`kc_schema 1`)](#4-contrato-de-documentación-kc_schema-1)
5. [El índice y el indexador](#5-el-índice-y-el-indexador)
6. [La App por dentro](#6-la-app-por-dentro)
7. [Seguridad e identidades](#7-seguridad-e-identidades)
8. [Despliegue y entornos](#8-despliegue-y-entornos)
9. [Fallos, recuperación y observabilidad](#9-fallos-recuperación-y-observabilidad)
10. [Límites y escala](#10-límites-y-escala)

---

## 1. Vista general

La documentación vive en cada repo `coaa-*`. El Knowledge Center arma un índice de solo lectura
leyendo esos repos desde GitHub y lo despliega **dentro** de una Databricks App. No usa Unity
Catalog, tablas, Volumes ni SQL warehouse: Databricks solo hospeda la App.

![Arquitectura de referencia](arquitectura.png)

Hay dos versiones del diagrama, cada una con una fuente HTML autocontenida (1920×1080). Las imágenes
son capturas a 2x de esos archivos:

- **Referencia técnica** ([`arquitectura.png`](arquitectura.png), fuente
  [`arquitectura.html`](arquitectura.html)). Muestra límites, servicios, identidades y conectores
  con su leyenda.
- **Resumen para presentaciones** ([`arquitectura-resumen.png`](arquitectura-resumen.png), fuente
  [`arquitectura-resumen.html`](arquitectura-resumen.html)). Muestra los mismos pasos con logos de
  cada tecnología.

**En una frase:** el workflow `kc-refresh` (cada hora, a mano o por aviso de un repo) clona
`README.md` y `docs/` de todos los repos `coaa-*`, los convierte en un `index.json` y despliega la
App con ese archivo; la App lo carga en memoria y muestra proyectos, modelos, documentos y linaje.

---

## 2. Componentes

| Componente | Dónde vive | Tecnología | Responsabilidad |
| --- | --- | --- | --- |
| Workflow `kc-refresh` | `.github/workflows/kc-refresh.yml` en este repo | GitHub Actions + `gh` + Databricks CLI | Disparo, armado del índice, build del frontend y despliegue de la App |
| Indexador | `src/kc_indexer/` | Python 3.11 (sin Spark) | Lista y clona los repos, valida el contrato, calcula salud y alertas, escribe `index.json` |
| Índice | `app/data/index.json` (generado, no versionado) | JSON | Fuente única para la App: catálogo, contenido y linaje |
| App `kc_app` | Bundle: `resources/kc_app.app.yml`, código en `app/` y `frontend/` | Databricks App: FastAPI (Python 3.11) + React 19 (Vite) | API de solo lectura y UI: proyectos, modelos, linaje, salud y búsqueda |
| Aviso opcional | Repo `kc-workflows`, `notify.yml@v2`, llamado desde cada `coaa-*` que lo quiera | GitHub Actions | Manda `repository_dispatch` (`kc-docs`) a este repo tras un push con cambios de documentación |
| Herramientas | `tools/` | bash | Armar el índice y compilar la App en local |

Código del repo:

```
analytics-knowledge-center/
├── src/kc_indexer/        # Indexador
│   ├── contract.py        #   reglas del contrato kc_schema 1 (puras)
│   ├── records.py         #   documentación de un repo → registros (puro, determinista)
│   └── build.py           #   E/S: gh repo list, clon parcial, index.json
├── app/                   # source_code_path de la Databricks App
│   ├── kc_app/main.py     #   FastAPI: endpoints, log de accesos, estáticos
│   ├── kc_app/data.py     #   carga del índice + armado puro (catálogo, linaje, búsqueda)
│   ├── requirements.txt
│   ├── data/index.json    #   índice (generado, no versionado)
│   └── static/            #   build del frontend (generado, no versionado)
├── frontend/src/          # React + TypeScript
│   ├── App.tsx            #   layout, barra lateral, enrutado
│   ├── route.ts           #   rutas por hash (compartibles)
│   ├── graph.ts           #   algoritmo del grafo de linaje (puro)
│   ├── links.ts           #   enlaces relativos entre documentos (puro)
│   ├── health.ts          #   resumen de salud (puro)
│   ├── Markdown.tsx       #   markdown seguro + Mermaid local
│   └── *.tsx              #   pantallas: Proyectos, Modelos, Proyecto, Modelo, LinajeGlobal, Salud, Buscar
├── resources/kc_app.app.yml  # la App del bundle
├── databricks.yml         # bundle: variables y targets
├── .github/workflows/     # kc-refresh.yml (armado y despliegue), ci.yml (calidad)
├── contract/              # JSON Schema de metadata_model.json
└── tools/                 # build_index.sh, build_app.sh
```

---

## 3. Flujo de armado y despliegue

```mermaid
sequenceDiagram
  autonumber
  actor Dev as Desarrollador
  participant R as Repo coaa-*
  participant N as kc-workflows/notify@v2 (opcional)
  participant K as kc-refresh (este repo)
  participant GH as API de GitHub
  participant DB as Databricks (bundle)
  participant A as App kc_app

  Dev->>R: push a main (cambia docs/** o README.md)
  opt el repo tiene el aviso
    R->>N: workflow_call
    N->>K: repository_dispatch kc-docs
  end
  Note over K: también corre cada hora en días hábiles<br/>y a mano (workflow_dispatch)
  K->>GH: gh repo list owner (no archivados, prefijo coaa-)
  loop por cada repo
    K->>GH: clon parcial: solo README.md y docs/
    K->>K: published_at = último commit que tocó README.md o docs/
    K->>K: build_records (contrato, salud, alertas, aristas)
  end
  alt algún repo falló
    K-->>K: termina en rojo, no despliega
  else todo bien
    K->>K: escribe app/data/index.json + npm build
    K->>DB: bundle deploy (sube app/ con el índice)
    K->>DB: bundle run kc_app
    DB->>A: reinicia con el código y el índice nuevos
  end
  A->>A: carga index.json en memoria al primer uso
```

Garantías del flujo:

- **Todo o nada.** El índice se escribe solo si todos los repos se leyeron bien. Si no, no hay
  despliegue y la App sigue con el índice anterior completo: nunca ve un repo a medio armar.
- **Idempotencia.** El armado parte siempre de cero y lee el estado actual de cada repo. Correrlo
  dos veces da el mismo índice, salvo la fecha de armado.
- **Concurrencia.** `concurrency: kc-refresh` sin cancelar: si llegan varios disparos mientras
  corre uno, queda uno solo en cola y ese lee el estado más reciente.
- **Sin cambios en los repos.** Un repo no necesita workflow ni credenciales para aparecer. El
  aviso solo acelera la actualización.

---

## 4. Contrato de documentación (`kc_schema 1`)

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
- **Tolerancia.** Nada del contrato rompe el armado del índice. Lo que falta o está mal se convierte en una
  alerta visible en la App y baja la salud.

---

## 5. El índice y el indexador

`index.json` tiene cinco claves:

| Clave | Un registro por | Campos principales |
| --- | --- | --- |
| `generated_at` | — | Instante del armado (ISO 8601, UTC) |
| `repos` | repo | `repo_name`, `repo_url`, `project_name` y `battlefield` (mayoría de sus modelos, battlefield solo del catálogo), `owner`, `description` (GitHub o primer párrafo del README), `topics`, `last_sha`, `published_at` (último commit de documentación), `n_models`, `has_readme`, `doc_health_score` (25% README + 75% promedio de modelos), `alerts_json` |
| `models` | modelo | `repo_name`, `model_id` (carpeta en `docs/`), campos de la ficha, `metrics_json`, `features_json`, `extra_json` (target, frequency, trained_at, mlflow y campos fuera del contrato), `has_model_card`, `has_lineage`, `lineage_source` (declarado o inferido), `tech_status` (completa, incompleta o ausente), `health` (45 ficha + 35 linaje + 20 técnica), `alerts_json` |
| `docs` | documento | `repo_name`, `path`, `model_id` (nulo para el README), `doc_type` (readme, metadata, lineage o technical), `content` (texto completo), `content_sha`, `size_bytes` |
| `edges` | arista de linaje | `repo_name`, `model_id`, `phase`, `src_table`, `dst_table` (nulo si la fase no declara salida), `is_final_output`, `confidence` |

Los campos `*_json` son texto JSON, para no atar el formato a campos opcionales del contrato.

```mermaid
flowchart TD
  L["gh repo list owner<br/>no archivados, nombre coaa-*"] --> C["Por repo: clon parcial<br/>(--filter=blob:none + sparse-checkout README.md, docs/)"]
  C --> M["manifest: repo, sha, url, descripción, topics,<br/>published_at = git log -1 -- README.md docs"]
  M --> BR["build_records(carpeta, manifest, now)"]
  subgraph PURE["Lógica pura, con pruebas (contract.py + records.py)"]
    BR --> D1["Descubrir modelos:<br/>subcarpetas de docs/ con ficha, lineage/ o technical/"]
    D1 --> D2["parse_metadata:<br/>JSON, obligatorios, enums, métricas numéricas"]
    D1 --> D3["parse_lineage:<br/>front matter steps → declarado<br/>o Mermaid/secciones → inferido"]
    D1 --> D4["technical_status:<br/>enlaces .md rotos → incompleta"]
    D2 & D3 & D4 --> H["Salud por modelo y por repo<br/>+ alertas + mayorías (project, battlefield, owner)"]
    H --> REC["Registros: repos · models · docs (con contenido) · edges"]
  end
  REC --> AS["assemble: une todos los repos → index.json"]
  C -. error de clon o lectura .-> F["FALLÓ en el log;<br/>al final, salida 1 sin escribir el índice"]
```

Detalles que importan:

- **`build_records` es determinista.** La misma documentación da los mismos registros, porque los
  JSON se serializan con claves ordenadas. Las pruebas pueden comparar igualdad.
- **Inferencia del linaje heredado.** El Mermaid registra etiquetas de nodos (incluidas las de
  líneas sin flecha) y aristas `-->`, `-->|fase|` y `&`. Las formas `[(x)]`, `[x]` y `{{x}}` se
  resuelven por fase. Si el Mermaid no muestra tablas intermedias, cada fase se une con la salida
  final y la App lo aclara («no declarada»).
- **Clon parcial.** `--filter=blob:none` trae el historial sin contenido de archivos, y el
  sparse-checkout baja solo `README.md` y `docs/`. Así `git log` puede fechar el último cambio de
  documentación sin descargar el código del repo.

---

## 6. La App por dentro

### 6.1 Estructura

```mermaid
flowchart LR
  subgraph BROWSER["Navegador"]
    UI["React 19 + TypeScript<br/>rutas por hash · grafo de linaje · markdown"]
    MM["Mermaid<br/>(carga diferida, securityLevel strict)"]
  end
  subgraph APPC["Databricks App (1 proceso uvicorn)"]
    FA["FastAPI kc_app.main<br/>/api/* + estáticos"]
    DA["kc_app.data<br/>armado puro + búsqueda"]
    IX[("data/index.json<br/>en memoria")]
  end

  UI -- "fetch /api/..." --> FA
  UI -.-> MM
  FA --> DA --> IX
```

- **Un solo proceso.** `uvicorn kc_app.main:app` sirve la API y el build de Vite (`app/static/`).
  En runtime no corre npm: el frontend llega ya compilado.
- **Datos.** `data.index()` lee `index.json` una vez, al primer uso, y lo guarda en memoria
  (`functools.cache`). Todas las respuestas salen de ahí; no hay llamadas a otros servicios.
  Como el índice solo cambia con un redeploy, no hace falta caché con vencimiento.

### 6.2 API

| Método y ruta | Devuelve |
| --- | --- |
| `GET /api/salud` | `{ok: true, generated_at}`: vida y fecha del índice desplegado |
| `GET /api/catalogo` | `{repos, models, stale_days, generated_at}`: repos con estado, días desde el último cambio, desactualizado y alertas; modelos con la ficha completa |
| `GET /api/linaje` | Todas las aristas `{repo, model, phase, src, dst, final, confidence}` |
| `GET /api/repos/{repo}/docs` | Documentos de un repo, sin contenido |
| `GET /api/doc?repo=&path=` | `{path, content, sha}`, o 404 si no está en el índice |
| `GET /api/buscar?q=` | Hasta 200 documentos que contienen `q` (al menos 3 caracteres, sin distinguir mayúsculas) en el contenido o la ruta, con apariciones y fragmento |

Cada llamada a `/api/*` deja en el log `acceso user=<email> path=<ruta>`, sin contenido. El
email viene del encabezado `X-Forwarded-Email`, que pone Databricks Apps.

### 6.3 Pantallas y rutas

| Ruta | Pantalla | Pregunta que responde |
| --- | --- | --- |
| `#/` | Proyectos: indicadores, tiles por battlefield, filtros, cards | ¿Qué proyectos hay y cómo están? |
| `#/modelos` | Tabla de todos los modelos | ¿Qué modelos hay, en qué estado y con qué métrica? |
| `#/p/<repo>[/modelos\|linaje\|readme]` | Proyecto | ¿Qué hace este proyecto y cuáles son sus modelos? |
| `#/p/<repo>/m/<modelo>[/ficha\|linaje\|tecnica[/<archivo>]]` | Modelo | ¿Qué hace, qué tablas usa y cómo son sus funciones? |
| `#/linaje[?sel=&det=1&bf=]` | Linaje global | ¿Qué se afecta si cambia una tabla? |
| `#/salud[?bf=]` | Salud de la documentación | ¿Qué está en producción y mal documentado? ¿Qué repos dejaron de actualizar su documentación? |
| `#/buscar?q=` | Búsqueda global | ¿Dónde se documenta una tabla, una variable o una función? |

Todas las rutas se pueden compartir: abrir la URL lleva a la misma pantalla con el mismo filtro
o la misma selección.

### 6.4 Grafo de linaje (`graph.ts`)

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

### 6.5 Renderizado de documentos (`Markdown.tsx`, `links.ts`)

- `react-markdown` con GFM. No admite HTML crudo, así que es seguro por construcción.
- Los bloques ` ```mermaid ` se dibujan con Mermaid empaquetado en la App, que se carga solo si
  hace falta, en modo `strict`.
- Los enlaces relativos se resuelven contra la ruta del documento:
  - si el destino está publicado, el enlace lleva a su pantalla en la App;
  - si no, se muestra tachado con «no publicado»;
  - los externos se abren en otra pestaña y las anclas quedan como texto.
- Las imágenes se omiten con un aviso, porque el índice solo guarda texto.

---

## 7. Seguridad e identidades

```mermaid
flowchart LR
  subgraph IDS["Identidades"]
    TK["Token de lectura de GitHub<br/>(cuenta de servicio)"]
    SPD["SP de despliegue<br/>(GitHub Actions)"]
    SPA["SP de la App<br/>(lo crea Databricks Apps)"]
    TEAM["Equipo<br/>(usuarios SSO)"]
    DT["Token del aviso<br/>(opcional)"]
  end
  REPOS["Repos coaa-*"]
  KC["Repo analytics-knowledge-center"]
  APP["App kc_app"]

  TK -- "Contents: read" --> REPOS
  DT -- "repository_dispatch" --> KC
  SPD -- "dueño: deploy y run" --> APP
  SPA -. "sin permisos de datos" .-> APP
  TEAM -- "CAN_USE" --> APP
```

| Identidad | Permisos | Dónde se guarda |
| --- | --- | --- |
| Token de lectura de GitHub (`KC_GITHUB_TOKEN`) | Lectura de contenido y metadatos de los repos `coaa-*` | Secret de este repo, o Vault |
| SP de despliegue | Crear y desplegar Apps en el workspace (es dueño de la App). **Ningún permiso de Unity Catalog** | `DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET` en este repo, o Vault |
| SP de la App | Ninguno: la App no tiene recursos de datos | Lo crea Databricks Apps |
| Equipo | `CAN_USE` sobre la App | `permissions` del target `prod` (variable `team_group`) |
| Token del aviso (`KC_DISPATCH_TOKEN`, opcional) | Disparar workflows en este repo | Secret de cada repo `coaa-*` u organización |

Otros controles:

- **Secretos.** Nunca se imprimen ni se versionan, y GitHub los enmascara en los logs. Con un
  gestor como Vault que entrega credenciales de vida corta, no hay secretos que rotar en GitHub.
- **Alcance del índice.** Todo el que puede usar la App ve toda la documentación indexada. El
  índice viaja en los archivos de la App, en la carpeta del bundle del SP de despliegue, que solo
  esa identidad puede escribir.
- **Contenido.** No se admite HTML crudo en markdown y Mermaid corre en modo `strict`. Las
  fuentes van empaquetadas (sin CDN) y no se muestran imágenes externas.
- **Auditoría.** El log de la App registra el usuario y la ruta de cada llamada a la API.

---

## 8. Despliegue y entornos

Lo de Databricks es código del bundle (`databricks.yml` + `resources/`): una sola App, `kc_app`,
con `source_code_path: ../app`, `config.command` con uvicorn y la variable `KC_STALE_DAYS`. No
declara recursos.

| | `dev` (por defecto) | `prod` |
| --- | --- | --- |
| Quién despliega | Una persona, con su perfil del CLI | El SP de despliegue, desde `kc-refresh` |
| Carpeta del bundle | `/Workspace/Users/<persona>/.bundle/...` | `/Workspace/Users/<service principal>/.bundle/...` (`mode: production`) |
| Acceso a la App | Solo quien despliega | Grupo `team_group` con `CAN_USE` |
| `app_name` | `kc-<usuario>` por defecto | `KC_APP_NAME` (por defecto `knowledge-center`) |

| Variable | Obligatoria | Descripción |
| --- | --- | --- |
| `app_name` | En `prod` | Nombre de la App: minúsculas, números y guiones, máximo 30 caracteres |
| `team_group` | En `prod` | Grupo de usuarios con acceso a la App |

```mermaid
flowchart LR
  A["tools/build_index.sh owner<br/>→ app/data/index.json"] --> B["tools/build_app.sh<br/>npm ci + vite build → app/static"]
  B --> C["databricks bundle deploy -t target<br/>sube app/ (código, estáticos e índice)"]
  C --> D["databricks bundle run kc_app -t target<br/>reinicia la App con lo nuevo"]
```

`sync.include` agrega `app/static/**` y `app/data/**`, que están en `.gitignore`; lo versionado ya
se sincroniza. No conviene poner patrones como `src/**`, porque también capturan las carpetas
`src/` de `node_modules`.

---

## 9. Fallos, recuperación y observabilidad

| Qué pasa | Qué se ve | Qué hacer |
| --- | --- | --- |
| Un repo no se puede leer (token sin acceso o vencido, red) | `kc-refresh` en rojo; el log marca el repo con `FALLÓ`. La App sigue con el índice anterior | Revisar el token y relanzar con *Run workflow* |
| Falla el despliegue (credenciales del SP, workspace) | `kc-refresh` en rojo en el paso «Desplegar la App» | Revisar el secreto del SP o Vault y relanzar |
| Documentación incompleta o mal formada | No es un fallo: hay alertas en la App y baja la salud | El dueño del repo corrige su documentación |
| Un repo `coaa-*` no aparece | Falta en el dashboard | Está archivado, no tiene el prefijo o el token no lo ve |
| El primer despliegue de una App nueva dice "No command to run" | Despliegue en FAILED seguido de uno exitoso | Nada: `bundle run` reintenta solo |
| La App no responde | 502 / error en la UI | `databricks apps logs <app>` y `bundle run kc_app` |

Dónde mirar:

- Corridas del armado y despliegue: pestaña Actions, workflow `kc-refresh`.
- Fecha del índice desplegado: barra lateral de la App o `/api/salud`.
- Logs de la App: `databricks apps logs <app>`, con los accesos por usuario.

---

## 10. Límites y escala

- **Volumen previsto:** unos 60 repos, con algunos cientos de modelos y unos mil documentos
  pequeños. El índice ocupa unos pocos MB y cabe holgado en memoria.
  - El catálogo y el linaje se mandan completos en una sola respuesta, y los filtros corren en el
    navegador.
  - La búsqueda recorre los documentos en memoria, sin índice de texto.
  - Las Apps tienen un límite de tamaño por archivo de código. Si `index.json` se acerca, se
    parte en un archivo por repo.
- **Latencia de actualización:** de 3 a 5 minutos desde el disparo (clonado, build y
  despliegue). Sin aviso, hay que sumar la espera hasta la siguiente corrida programada.
- **Tiempo de armado:** crece con la cantidad de repos (un clon parcial por repo, en serie).
  Con unos 60 repos es cuestión de minutos.
- **Databricks Free Edition (si se usa para pruebas):** 3 Apps como máximo, que se apagan a las
  24 h.
