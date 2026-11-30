-- Knowledge Center de Analytics: permisos mínimos por identidad (GUIA §5, RFC-001).
-- Lo revisa y ejecuta un administrador. Reemplazar ${catalog}, ${schema} y los application_id
-- de cada service principal (entre backticks).

-- 1) SP publicador (GitHub Actions): solo escribe en el Volume.
GRANT USE CATALOG ON CATALOG `${catalog}` TO `${sp_publicador}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`${schema}` TO `${sp_publicador}`;
GRANT READ VOLUME, WRITE VOLUME ON VOLUME `${catalog}`.`${schema}`.kc_raw TO `${sp_publicador}`;

-- 2) SP del job kc-indexer (run_as): lee y escribe el Volume, crea y modifica las tablas kc_*.
GRANT USE CATALOG ON CATALOG `${catalog}` TO `${sp_indexador}`;
GRANT USE SCHEMA, CREATE TABLE, MODIFY, SELECT ON SCHEMA `${catalog}`.`${schema}` TO `${sp_indexador}`;
GRANT READ VOLUME, WRITE VOLUME ON VOLUME `${catalog}`.`${schema}`.kc_raw TO `${sp_indexador}`;

-- 3) SP de la App: solo lectura de las tablas. No accede al Volume (ADR-001).
--    El bundle ya los otorga al desplegar (recursos uc_securable y sql_warehouse de resources/kc_app.app.yml)
--    si quien despliega puede otorgarlos. Este bloque queda para el caso en que lo haga un administrador.
GRANT USE CATALOG ON CATALOG `${catalog}` TO `${sp_app}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`${schema}` TO `${sp_app}`;
GRANT SELECT ON TABLE `${catalog}`.`${schema}`.kc_repos TO `${sp_app}`;
GRANT SELECT ON TABLE `${catalog}`.`${schema}`.kc_models TO `${sp_app}`;
GRANT SELECT ON TABLE `${catalog}`.`${schema}`.kc_docs TO `${sp_app}`;
GRANT SELECT ON TABLE `${catalog}`.`${schema}`.kc_lineage_edges TO `${sp_app}`;

-- 4) Equipo: acceso solo a través de la App (permiso CAN USE en la App). Sin permisos directos aquí.
