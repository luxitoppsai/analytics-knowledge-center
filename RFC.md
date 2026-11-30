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
| Almacenamiento | UC Volume `kc_raw` y tablas Delta en `<catalog>.<schema>` |
| Disparo del indexado | File arrival trigger sobre `_inbox/` |
| Seguridad de la App | Solo lectura, service principal propio, SSO del workspace |
| Stack de la App | Streamlit con la capa de datos separada de la UI. *Se confirma en la fase 2* |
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

*(Esta sección se completa al cerrar la fase 0.)*

## 6. Propuesta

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

1. ¿Cómo son hoy los repos `coaa-*` reales? Ver el cuestionario de la fase 0.2.
2. ¿Dónde viven los mocks: en carpetas dentro de este repo (`mocks/`) o como repos propios en
   `luxitoppsai`? Para probar la publicación de la fase 1 hace falta al menos un repo real en
   GitHub.
3. ¿Hay un workspace de Databricks propio para probar, o la fase 1 se valida directamente en el
   banco?
4. Valores reales del entorno, o dejarlos como variables.
