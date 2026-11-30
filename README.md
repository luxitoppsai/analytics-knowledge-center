# analytics-knowledge-center

Knowledge Center de Analytics: una Databricks App de solo lectura que lista los repos `coaa-*` y
muestra la documentación de cada modelo (README, model card, linaje y doc técnica). La documentación
vive en cada repo; GitHub Actions la publica en un Volume de Unity Catalog y un job la indexa en
tablas Delta.

> **RFC primero.** No se programa hasta que [`RFC.md`](RFC.md) esté en `estado: aceptado`.
> Estado actual: **fase 0 (descubrimiento y contrato)**, RFC en borrador.

- Especificación de origen: [`GUIA.md`](GUIA.md)
- Segundo cerebro: ver [`PROJECT.md`](PROJECT.md)
