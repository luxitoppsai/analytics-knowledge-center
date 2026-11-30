-- Knowledge Center de Analytics: tablas del índice (contrato kc_schema 1, RFC-001 §5.4).
-- Idempotente. El indexador lo ejecuta al arrancar; también se puede correr a mano para revisión.
-- ${catalog} y ${schema} se reemplazan antes de ejecutar.

CREATE TABLE IF NOT EXISTS `${catalog}`.`${schema}`.kc_repos (
  repo_name        STRING NOT NULL COMMENT 'Clave lógica',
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
  doc_health_score DOUBLE,
  alerts_json      STRING
) COMMENT 'Un registro por repo coaa-* publicado';

CREATE TABLE IF NOT EXISTS `${catalog}`.`${schema}`.kc_models (
  repo_name      STRING NOT NULL COMMENT 'Clave lógica: (repo_name, model_id)',
  model_id       STRING NOT NULL,
  model_name     STRING,
  project        STRING,
  battlefield    STRING,
  status         STRING,
  version        STRING,
  model_type     STRING,
  algorithm      STRING,
  framework      STRING,
  owner          STRING,
  description    STRING,
  metrics_json   STRING,
  features_json  STRING,
  extra_json     STRING,
  has_model_card BOOLEAN,
  has_lineage    BOOLEAN,
  lineage_source STRING COMMENT 'declarado | inferido',
  tech_status    STRING COMMENT 'completa | incompleta | ausente',
  health         DOUBLE,
  alerts_json    STRING,
  indexed_at     TIMESTAMP
) COMMENT 'Un registro por modelo (carpeta docs/<model_id>/)';

CREATE TABLE IF NOT EXISTS `${catalog}`.`${schema}`.kc_docs (
  repo_name   STRING NOT NULL COMMENT 'Clave lógica: (repo_name, path)',
  path        STRING NOT NULL,
  model_id    STRING COMMENT 'Nulo para documentos de nivel repo',
  doc_type    STRING COMMENT 'readme | metadata | lineage | technical',
  content     STRING,
  content_sha STRING,
  size_bytes  BIGINT,
  indexed_at  TIMESTAMP
) COMMENT 'Contenido de cada documento publicado (ADR-001)';

CREATE TABLE IF NOT EXISTS `${catalog}`.`${schema}`.kc_lineage_edges (
  repo_name       STRING NOT NULL,
  model_id        STRING NOT NULL,
  phase           STRING,
  src_table       STRING NOT NULL,
  dst_table       STRING COMMENT 'Nulo si la salida de la fase no está documentada',
  is_final_output BOOLEAN,
  confidence      STRING COMMENT 'declarado | inferido',
  indexed_at      TIMESTAMP
) COMMENT 'Aristas de linaje tabla → tabla por modelo y fase';
