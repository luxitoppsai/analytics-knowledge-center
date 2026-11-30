---
type: rfc
proyecto: "analytics-knowledge-center"
rfc: RFC-001
estado: borrador   # borrador | en-revision | aceptado | rechazado | superado
fecha: 2026-11-29
fase_actual: 0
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

## 5. Contrato de documentación (abierto, se cierra en la fase 0)

Punto de partida: la sección 4 de la guía. Ahí se definen `docs/models/<model_id>/` con
`model_card.md`, `lineage.md` y `api.md`, el front matter con `kc_schema` y el `manifest.json`.

Proceso de cierre:

1. Luis describe cómo son hoy los repos reales: estructura, archivos y formato de cada uno.
2. Se construyen 2 o 3 repos mock fieles a esa descripción, incluidos los casos feos.
3. Informe de brechas: contrato de la guía contra los mocks.
4. Se decide para cada brecha si se ajusta el contrato o la skill de autodocumentación.
5. Se fija el contrato `kc_schema: 1`, con ejemplos válidos e inválidos.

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
| 6 | `project` y `battlefield` en el front matter | Pendiente de definir dónde viven | Por definir (pregunta abierta 5) |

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

*(Esta sección se completa al cerrar la fase 0.)*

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
| 2. Dashboard y despliegue | Dashboard y PRs del workflow mínimo en todos los `coaa-*` |
| 3. Proyecto y modelo | README, pestañas por modelo, Mermaid, estados vacíos |
| 4. Mejoras | Salud de documentación, linaje inverso, búsqueda global |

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
5. ¿Dónde vive `battlefield` (y el nombre legible del proyecto)?
6. Si el repo tiene un solo modelo, ¿la carpeta `docs/<modelo>/` existe igual?
7. ¿Hay un `.md` por fase dentro de `lineage/` o uno solo con secciones? ¿Quién lo genera?
8. ¿Dónde está el estado del modelo (desarrollo, producción o retirado)? ¿En `metadata_model.json`?
