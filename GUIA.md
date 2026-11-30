# Knowledge Center de Analytics: guía de implementación

Nov 29, 2026 · @Luis Sanchez

## Objetivo y alcance

Construir un knowledge center para los repositorios `coaa-*` de la organización Data y Analytics: una Databricks App que lista cada proyecto con sus datos clave y abre su documentación separada por modelo (README, model card, linaje, documentación técnica). La documentación vive en cada repo; el knowledge center solo guarda un reflejo de lectura que se actualiza con cada push a main.

**Incluye**

- Dashboard con un renglón por repo `coaa-*` (proyecto, battlefield, modelos, estado, frescura de la documentación).
- Página de proyecto con README y navegación por modelo: model card, linaje, doc técnica y enlace al repo.
- Publicación automática desde GitHub Actions hacia Unity Catalog, e indexado en tablas Delta.

**No incluye**

- Repos `lhcl-*` (pertenecen a Data).
- Edición de documentos desde la App: es de solo lectura.
- GitHub Pages y GitHub App: no están habilitados.

**Cómo usar esta guía con un agente LLM de CLI**

1. Entrega el documento completo como especificación y pide que trabaje fase por fase (sección 9).
2. Antes de escribir código, el agente valida los supuestos de la sección 10 contra el repo y el workspace reales, y pregunta lo que no pueda verificar.
3. Los valores entre `<...>` (catálogo, schema, organización, host del workspace) son datos del equipo: el agente los pide, nunca los inventa.
4. Ante conflicto entre esta guía y lo que observa en los repos reales, el agente se detiene y lo reporta antes de adaptar el diseño.

## Arquitectura y flujo

Cada push a main en un repo `coaa-*` publica su documentación en un Volume de Unity Catalog; un job la indexa y la App la muestra.

&#91;embedded content: arquitectura · 2 zonas, 7 componentes\]

El workflow solo copia archivos y deja una señal: ni el job ni la App hablan con GitHub. La App lee las tablas Delta para el dashboard y el Volume para el contenido de cada documento.

**Flujo, paso a paso**

1. Un push a main cambia `docs/**` o el README de un repo `coaa-*`.
2. El workflow reutilizable corre en un runner propio, obtiene credenciales del service principal desde Vault y genera un PAT de vida corta.
3. Sube README, `docs/` y `manifest.json` a `kc_raw/<repo>/`, y al final escribe una señal en `_inbox/`.
4. La llegada de la señal dispara el job de indexado, que parsea los documentos y actualiza las tablas Delta.
5. La App, con su propio service principal, consulta Delta y lee los `.md` del Volume; el equipo entra por SSO.

## Decisiones y restricciones acordadas

Estas decisiones ya están tomadas; el agente no las reabre sin una razón técnica concreta.

| Tema | Decisión | Motivo |
| --- | --- | --- |
| Hosting | Databricks App | GitHub Pages no está habilitado |
| Fuente de verdad | Cada repo `coaa-*`; Volume y Delta son un reflejo de solo lectura | Evita duplicar documentación |
| Ingesta | Push desde GitHub Actions al hacer push a main | Sin polling y sin GitHub App |
| GitHub App | No disponible, no se usa | Restricción actual |
| Runners | Propios (self-hosted), alcanzan el workspace | Ya validado |
| Autenticación | Vault entrega credenciales del service principal y se genera un PAT de Databricks de vida corta | Flujo ya existente en el equipo |
| Almacenamiento | UC Volume `kc_raw` más tablas Delta en `<catalog>.<schema>` | Se pueden crear tablas |
| Disparo del indexado | File arrival trigger sobre una carpeta `_inbox/` | El indexado queda desacoplado de la subida |
| Seguridad de la App | Solo lectura, service principal propio, acceso por SSO del workspace | Mínimo privilegio |
| Stack de la App | Streamlit con una capa de datos separada de la UI (propuesta, ver sección 8) | Equipo Python, entrega rápida |

**Reglas transversales**

- Ningún token ni secreto aparece en logs, en el repo ni en archivos generados.
- Todo proceso es idempotente: ejecutarlo dos veces con la misma entrada deja el mismo estado.
- Toda la infraestructura de Databricks (job, app, permisos) se declara como código, preferentemente con Databricks Asset Bundles.

## Contrato de documentación

El contrato es lo que une todo: las skills de autodocumentación lo producen, el workflow lo publica, el job lo indexa y la App lo muestra. Lo que sigue es el contrato objetivo. El agente debe compararlo primero con un repo real (sección 9, fase 0) y proponer los ajustes a las skills antes de implementar el resto.

**Estructura de carpetas en cada repo**

```text
<repo>/
  README.md
  docs/
    models/
      <model_id>/
        model_card.md
        lineage.md
        api.md          # documentación técnica generada desde docstrings Sphinx
```

Un proyecto puede tener uno o varios modelos: cada uno es una carpeta bajo `docs/models/`. El nombre de la carpeta es el `model_id`: estable, en minúsculas, sin espacios. La ruta estándar actual de las skills está por confirmar y puede diferir de esta propuesta.

**Front matter de `model_card.md`**

```yaml
---
kc_schema: 1
project: <nombre del proyecto>
battlefield: <battlefield al que pertenece>
model_id: <igual al nombre de la carpeta>
model_name: <nombre legible>
version: 2.1.0
status: desarrollo   # desarrollo | produccion | retirado
model_type: <p. ej. clasificacion, regresion>
owner: <equipo o persona>
metrics:
  auc: 0.87
---
```

**Front matter de `lineage.md`**

```yaml
---
kc_schema: 1
tables:
  - name: <catalogo>.<schema>.<tabla>
    access: read     # read | write
---
```

El cuerpo del linaje puede seguir siendo markdown libre (tablas, Mermaid); el front matter es lo que permite consultas como «¿qué modelos consumen la tabla X?».

**Manifest que publica el workflow** (`manifest.json`)

```json
{
  "kc_schema": 1,
  "repo": "coaa-ejemplo",
  "sha": "<commit sha>",
  "ref": "main",
  "url": "https://<host-github>/<org>/coaa-ejemplo",
  "published_at": "2026-11-29T20:00:00Z",
  "description": "<descripción del repo>",
  "topics": []
}
```

**Reglas de tolerancia**

- Si falta el front matter o un archivo, el indexador no falla: registra el modelo y marca la carencia en los indicadores de salud de documentación.
- Las claves desconocidas se guardan en un campo `extra_json`, sin descartarlas.
- `project` y `battlefield` se toman del front matter; si faltan, del manifest o de las propiedades del repo en GitHub, cuando existan.
- La versión del contrato (`kc_schema`) permite evolucionarlo sin romper repos antiguos.

## Recursos en Unity Catalog

Todo vive en un único schema, `<catalog>.<schema>` (por ejemplo `analytics.knowledge_center`). El agente pide el catálogo y el schema reales antes de crear nada, y entrega los comandos como un script reproducible.

**Volume y disposición de archivos**

```sql
CREATE VOLUME IF NOT EXISTS <catalog>.<schema>.kc_raw;
```

```text
/Volumes/<catalog>/<schema>/kc_raw/
  <repo>/README.md
  <repo>/docs/models/<model_id>/{model_card,lineage,api}.md
  <repo>/manifest.json
  _inbox/<repo>__<sha>.json     # señal de «hay algo nuevo»; el job la procesa y la archiva
  _processed/                   # señales ya procesadas
```

**Tablas del índice**

```sql
CREATE TABLE IF NOT EXISTS <catalog>.<schema>.kc_repos (
  repo_name        STRING NOT NULL,   -- clave lógica
  repo_url         STRING,
  project_name     STRING,
  battlefield      STRING,
  owner            STRING,
  description      STRING,
  topics           ARRAY<STRING>,
  last_sha         STRING,
  published_at     TIMESTAMP,
  indexed_at       TIMESTAMP,
  n_models         INT,
  has_readme       BOOLEAN,
  doc_health_score DOUBLE
);

CREATE TABLE IF NOT EXISTS <catalog>.<schema>.kc_models (
  repo_name       STRING NOT NULL,    -- clave lógica: (repo_name, model_id)
  model_id        STRING NOT NULL,
  model_name      STRING,
  version         STRING,
  status          STRING,
  model_type      STRING,
  owner           STRING,
  metrics_json    STRING,
  model_card_path STRING,
  lineage_path    STRING,
  api_path        STRING,
  has_model_card  BOOLEAN,
  has_lineage     BOOLEAN,
  has_api_doc     BOOLEAN,
  extra_json      STRING,
  indexed_at      TIMESTAMP
);

CREATE TABLE IF NOT EXISTS <catalog>.<schema>.kc_docs (
  repo_name    STRING NOT NULL,       -- clave lógica: (repo_name, path)
  model_id     STRING,                -- nulo para documentos de nivel repo
  doc_type     STRING,                -- readme | model_card | lineage | api | other
  path         STRING NOT NULL,
  content_sha  STRING,
  size_bytes   BIGINT,
  indexed_at   TIMESTAMP
);

CREATE TABLE IF NOT EXISTS <catalog>.<schema>.kc_table_usage (
  repo_name  STRING NOT NULL,
  model_id   STRING NOT NULL,
  table_fqn  STRING NOT NULL,         -- <catalogo>.<schema>.<tabla>
  access     STRING,                  -- read | write
  indexed_at TIMESTAMP
);
```

El contenido de los `.md` no se copia a Delta: la App lo lee del Volume. `kc_table_usage` habilita el linaje inverso y puede llegar en una fase posterior.

**Permisos por identidad**

| Identidad | Permisos mínimos |
| --- | --- |
| SP que publica desde Actions | `USE CATALOG`, `USE SCHEMA`, `WRITE VOLUME` sobre `kc_raw` |
| Job de indexado (run as) | Lo anterior más `READ VOLUME`, `CREATE TABLE` y `MODIFY` en el schema, y compute serverless o un cluster pequeño |
| SP de la App | `USE CATALOG`, `USE SCHEMA`, `READ VOLUME` sobre `kc_raw`, `SELECT` sobre las cuatro tablas y acceso a un SQL warehouse |
| Equipo (usuarios) | Acceso a la App; sin permisos directos sobre el Volume |

El agente prepara los `GRANT` correspondientes como script separado, para que un administrador los revise y ejecute.

## Publicación desde GitHub Actions

Tres piezas: un workflow reutilizable en un repo central (`<org>/kc-workflows`), una acción compuesta que autentica contra Databricks, y un workflow mínimo en cada repo `coaa-*` que invoca al reutilizable.

**1. Workflow mínimo en cada repo `coaa-*`**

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

Solo se dispara con push a main (nunca con pull requests), para que código no revisado no corra con credenciales.

**2. Workflow reutilizable** (`publish-docs.yml` en `kc-workflows`)

```yaml
name: publish-docs
on:
  workflow_call:
    inputs:
      volume_root:
        type: string
        required: true
jobs:
  publish:
    runs-on: [self-hosted]          # etiquetas del runner que alcanza Databricks
    steps:
      - uses: actions/checkout@v4
      - uses: databricks/setup-cli@main   # fijar versión o usar el espejo interno
      - name: Autenticación (Vault, SP, PAT)
        uses: <org>/kc-workflows/.github/actions/databricks-auth@v1
      - name: Publicar documentación
        shell: bash
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          REPO="${GITHUB_REPOSITORY#*/}"
          ROOT="dbfs:${{ inputs.volume_root }}"
          DEST="$ROOT/$REPO"

          # manifest: metadatos mínimos; description y topics son opcionales
          DESC=$(gh api "repos/$GITHUB_REPOSITORY" --jq '.description // ""' 2>/dev/null || echo "")
          TOPICS=$(gh api "repos/$GITHUB_REPOSITORY/topics" --jq '.names' 2>/dev/null || echo "[]")
          jq -n --arg repo "$REPO" --arg sha "$GITHUB_SHA" --arg ref "$GITHUB_REF_NAME" \
             --arg url "$GITHUB_SERVER_URL/$GITHUB_REPOSITORY" --arg desc "$DESC" \
             --arg ts "$(date -u +%FT%TZ)" --argjson topics "$TOPICS" \
             '{kc_schema:1, repo:$repo, sha:$sha, ref:$ref, url:$url,
               published_at:$ts, description:$desc, topics:$topics}' > manifest.json

          databricks fs rm -r "$DEST" || true
          [ -f README.md ] && databricks fs cp README.md "$DEST/README.md" --overwrite
          [ -d docs ] && databricks fs cp -r docs "$DEST/docs" --overwrite
          databricks fs cp manifest.json "$DEST/manifest.json" --overwrite

          # ÚLTIMO: la señal que dispara el job de indexado
          databricks fs cp manifest.json "$ROOT/_inbox/${REPO}__${GITHUB_SHA}.json" --overwrite
```

**3. Acción compuesta `databricks-auth`**

Debe reutilizar el mecanismo que el equipo ya usa en otros pipelines. Contrato de la acción:

1. Obtener de Vault las credenciales del service principal.
2. Generar un PAT de Databricks con vida corta (unos 15 minutos).
3. Enmascararlo con `::add-mask::` antes de usarlo.
4. Exportar `DATABRICKS_HOST` y `DATABRICKS_TOKEN` a `$GITHUB_ENV`.

El agente no inventa este paso: pide un ejemplo de un workflow existente que ya autentique contra Databricks y lo copia. Si el SP permite OAuth M2M, puede omitirse el PAT usando `DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET`.

**4. Despliegue inicial en los repos**

- La skill de autodocumentación debe generar el workflow mínimo del punto 1 en cada repo nuevo.
- Para los repos `coaa-*` existentes, un script de una sola vez con `gh` abre un pull request en cada uno que agrega ese archivo.
- `DATABRICKS_HOST` va como variable de la organización; las credenciales de Vault se resuelven en el runner, no se guardan en GitHub.

## Job de indexado

Un job de Databricks lee los archivos publicados, extrae metadatos y mantiene al día las tablas del índice. Se dispara por llegada de archivos a `_inbox/` y también se puede ejecutar a mano con un modo `--full` que reindexa todos los repos del Volume (recuperación ante fallos).

**Lógica, en orden**

1. Listar las señales en `_inbox/`; si hay varias del mismo repo, quedarse con la más reciente según `published_at`.
2. Leer `manifest.json` del repo. Si su `sha` ya es el `last_sha` de `kc_repos`, archivar la señal y seguir (idempotencia).
3. Recorrer `docs/models/*/`. Por cada modelo: leer el front matter de `model_card.md`, las tablas declaradas en el front matter de `lineage.md`, y registrar si existen `api.md` y cada archivo.
4. Hacer `MERGE` en `kc_repos`, `kc_models`, `kc_docs` y `kc_table_usage`, y borrar de cada tabla las filas de ese repo que ya no existen en el origen (`WHEN NOT MATCHED BY SOURCE` restringido al repo).
5. Calcular `doc_health_score` y `n_models`.
6. Mover la señal a `_processed/`. Si un repo falla, moverla a `_failed/` junto con un archivo de error, y continuar con los demás: un repo dañado no bloquea al resto.

**Indicador de salud de documentación** (propuesta, ajustable)

```text
salud_modelo = 0.45 * has_model_card + 0.35 * has_lineage + 0.20 * has_api_doc
salud_repo   = 0.25 * has_readme + 0.75 * promedio(salud_modelo)
sin modelos  = 0.25 * has_readme
```

**Parseo del linaje**

- Fuente principal: la lista `tables` del front matter de `lineage.md`.
- Respaldo de menor confianza: expresión regular para nombres de tres partes (`catalogo.schema.tabla`) en el cuerpo del archivo, marcada como tal en la tabla. El agente decide si hace falta tras ver un linaje real.

**Estructura del código**

- Paquete `kc_indexer/` con funciones puras (`parse_model_card`, `parse_lineage`, `health_score`) y pruebas unitarias con fixtures de modelos completos, incompletos y sin front matter.
- Un punto de entrada delgado que lee del Volume, llama a las funciones y escribe en Delta.
- Dependencias mínimas: `python-frontmatter` y `pyyaml`.

**Definición del job en el bundle**

```yaml
resources:
  jobs:
    kc_indexer:
      name: kc-indexer
      trigger:
        file_arrival:
          url: /Volumes/<catalog>/<schema>/kc_raw/_inbox/
          min_time_between_triggers_seconds: 60
          wait_after_last_change_seconds: 30
      tasks:
        - task_key: index
          spark_python_task:
            python_file: src/kc_indexer/main.py
            parameters: ["--catalog", "<catalog>", "--schema", "<schema>"]
          environment_key: default
      environments:
        - environment_key: default
          spec:
            client: "1"
            dependencies: [python-frontmatter, pyyaml]
      run_as:
        service_principal_name: <application_id_del_sp_del_job>
```

El agente valida este fragmento con `databricks bundle validate` y contra la documentación vigente de Databricks, en particular los límites del file arrival trigger (número de archivos observados y comportamiento con subcarpetas). Por eso las señales van en una carpeta plana `_inbox/`.

## Databricks App

La App es de solo lectura: consulta las tablas del índice para el dashboard y lee los `.md` del Volume para mostrarlos. Se despliega con el mismo bundle que el job y corre con su propio service principal, con los permisos mínimos de la sección 5. Los usuarios entran por el SSO del workspace.

**Stack propuesto**

- Streamlit con navegación multipágina y parámetros en la URL, porque el equipo trabaja en Python y permite entregar rápido.
- Una capa de datos separada de la UI (`kc_app/data.py`): consultas SQL por `databricks-sql-connector` y lectura de archivos por el SDK de Databricks. Si Streamlit queda corto en navegación o renderizado, se cambia la UI sin tocar los datos.
- El agente confirma esta elección con el usuario antes de construir la interfaz.

**Páginas**

| Ruta | Contenido | Fase |
| --- | --- | --- |
| Dashboard `/` | Tabla de repos `coaa-*` con proyecto, battlefield, owner, número de modelos, estado, última publicación y salud de documentación; filtros por battlefield, estado y owner; búsqueda por nombre | 2 |
| Proyecto `?repo=<repo>` | Datos del repo, botón «​Abrir repo​», README renderizado y tarjetas de sus modelos | 3 |
| Modelo `?repo=<repo>&model=<id>&tab=<tab>` | Selector de modelo y pestañas Model card, Linaje y Doc técnica; botón «​Abrir repo​» | 3 |
| Salud de documentación | Repos y modelos con documentos faltantes o desactualizados | 4 |
| Linaje inverso | Dada una tabla, los modelos que la consumen (`kc_table_usage`) | 4 |
| Búsqueda global | Texto completo sobre los documentos | 4 |

**Renderizado de markdown**

- Convertir markdown a HTML con una librería estándar y sanear el resultado; no se permite HTML crudo.
- Los bloques Mermaid (típicos en el linaje) se dibujan con una copia local de Mermaid empaquetada en la App, sin depender de un CDN externo.
- Los enlaces relativos entre documentos del mismo repo se reescriben a rutas de la App; las imágenes relativas se leen del Volume o se omiten con un aviso.
- Caché de lectura con una clave que incluya la ruta y el `content_sha`, con vida corta.

**Comportamiento esperado**

- Estados vacíos claros: «Este modelo no tiene linaje publicado» en lugar de un error.
- Etiqueta de frescura («publicado hace N días») y marca visible cuando pasa de un umbral configurable.
- Registrar en logs el usuario que consulta cada página, sin guardar contenido.
- Los recursos de la App (warehouse y Volume) se declaran en el bundle; el agente verifica los tipos de recurso soportados en la documentación vigente de Databricks Apps.

## Fases y criterios de aceptación

El agente trabaja una fase a la vez y no pasa a la siguiente hasta cumplir los criterios y obtener la aprobación del usuario. Al cerrar cada fase entrega un resumen corto de lo hecho, lo probado y lo pendiente.

| Fase | Entregables | Criterio de aceptación |
| --- | --- | --- |
| 0. Descubrimiento y contrato | Inspección de un repo `coaa-*` real; informe de brechas entre la documentación actual y el contrato (sección 4); lista de ajustes a las skills de autodocumentación; valores de `<catalog>`, `<schema>`, `<org>` y etiquetas del runner | Informe aprobado por el usuario y contrato versión 1 cerrado |
| 1. Ingesta de punta a punta con un repo piloto | Scripts de DDL y de `GRANT`; bundle con el job; acción `databricks-auth`; workflow reutilizable y workflow mínimo; paquete `kc_indexer` con pruebas | Un push a main en el piloto deja docs, manifest y señal en el Volume y, en pocos minutos, las filas correctas en las cuatro tablas; reprocesar el mismo `sha` no cambia nada; ningún secreto aparece en logs; un repo con documentación incompleta no rompe el job |
| 2. Dashboard y despliegue a todos los repos | Página del dashboard con filtros y búsqueda; pull requests con el workflow mínimo en todos los `coaa-*` | El dashboard lista los repos publicados con sus datos clave; cada repo `coaa-*` publica o queda registrado como pendiente en un reporte |
| 3. Páginas de proyecto y de modelo | README renderizado, selector de modelo, pestañas Model card, Linaje (con Mermaid) y Doc técnica, botón al repo, estados vacíos | Desde el dashboard, un clic lleva al proyecto y de ahí a cada documento de cada modelo; enlaces directos compartibles; un modelo sin linaje muestra un aviso, no un error |
| 4. Mejoras | Salud de documentación, linaje inverso con `kc_table_usage`, búsqueda global, refresco bajo demanda | Consultas de ejemplo verificadas contra datos reales; el usuario valida que responden sus preguntas de gobierno |

**Verificación transversal**

- Cada fase incluye pruebas que el agente ejecuta y cuyos resultados reporta; no se declara «hecho» sin haberlas corrido.
- Los scripts de infraestructura se ejecutan primero en modo de validación (`bundle validate`, revisión de DDL) y solo después contra el workspace, con aprobación del usuario.

## Supuestos a validar y reglas de trabajo

**Supuestos que el agente verifica en la fase 0**

| Supuesto | Cómo verificarlo | Si no se cumple |
| --- | --- | --- |
| La estructura real de `docs/` y los formatos de model card y linaje se parecen al contrato | Inspeccionar un repo `coaa-*` y pedir un ejemplo de cada archivo | Ajustar el contrato o las skills; informar la diferencia |
| Se puede crear un schema, un Volume y tablas en Unity Catalog | Preguntar el catálogo y probar con un objeto de prueba | Pedir permisos al administrador antes de seguir |
| Los runners llegan al workspace y a Vault | Ejecutar un workflow de prueba que liste el Volume | Resolver la red antes de la fase 1 |
| El mecanismo Vault, SP y PAT es reutilizable | Pedir un workflow existente que ya autentique contra Databricks | Definir con el equipo cómo obtener el token |
| Las acciones `actions/checkout` y `databricks/setup-cli` están disponibles en el GitHub del banco | Probar en un repo de prueba | Usar copias internas o instalar el CLI desde un artefacto propio |
| El file arrival trigger funciona sobre el Volume con las señales en `_inbox/` | Probar con un archivo de prueba y revisar límites en la documentación vigente | Cambiar a un job programado cada pocos minutos que compare `sha` |
| La App puede usar un SQL warehouse y leer el Volume | Revisar los recursos soportados por Databricks Apps en el workspace | Leer solo del Volume con un `index.json` generado por el job |
| La documentación no contiene datos que deban restringirse más allá del equipo | Preguntar al usuario quién debe tener acceso | Limitar el acceso de la App por grupo |
| El volumen es de decenas de repos y unos cientos de documentos | Contar repos `coaa-*` y modelos | Reconsiderar caché, paginación y búsqueda |

**Reglas de trabajo para el agente**

- No inventar nombres, rutas ni credenciales: lo que falta se pregunta.
- Cambios en repos del equipo, siempre por pull request y nunca con push directo a main.
- Los scripts de DDL, `GRANT` y despliegue se entregan para revisión y se ejecutan solo con aprobación explícita del usuario.
- Nunca imprimir ni almacenar secretos; revisar los logs de cada workflow antes de darlo por bueno.
- Si lo que observa contradice esta guía, detenerse y reportarlo antes de seguir.
- Dejar en el repo del knowledge center un README operativo: arquitectura, cómo reindexar con `--full`, cómo rotar credenciales y cómo agregar un campo nuevo al contrato.
