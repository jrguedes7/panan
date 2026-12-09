-- Catálogo PostgreSQL (12+) no formato portátil 1, em um único documento JSON.
-- Somente leitura: consulta apenas pg_catalog. Uma única instrução lê um snapshot consistente.
-- Edite o bloco "params" em uma cópia. Use uma sessão dedicada e um serviço psql local.
--   psql "service=catalogo_leitura" -X -q -v ON_ERROR_STOP=1 -At -f catalogo_postgresql.sql
-- Partições filhas ficam fora do mapa; a tabela particionada as representa.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '60s';
SET LOCAL lock_timeout = '5s';
WITH params AS (
  SELECT
    'PROJETO'::text    AS project,       -- identificador estável do projeto
    'AMBIENTE'::text   AS environment,   -- ex.: local, teste, homologacao, producao
    'INSTANCIA'::text  AS instance,      -- nome lógico do servidor, sem credenciais
    NULL::text[]       AS only_schemas   -- NULL = todos os esquemas de usuário; ou ARRAY['public']
),
rel AS (
  SELECT c.oid, c.relkind, c.relrowsecurity, n.nspname,
         format('%I.%I', n.nspname, c.relname) AS qname
  FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
  CROSS JOIN params p
  WHERE c.relkind IN ('r', 'p', 'f')
    AND NOT c.relispartition
    AND n.nspname NOT IN ('pg_catalog', 'information_schema')
    AND n.nspname NOT LIKE 'pg\_toast%' AND n.nspname NOT LIKE 'pg\_temp\_%'
    AND (p.only_schemas IS NULL OR n.nspname = ANY (p.only_schemas))
),
cols AS (
  SELECT r.oid,
         jsonb_object_agg(a.attname, jsonb_strip_nulls(jsonb_build_object(
           'type', format_type(a.atttypid, a.atttypmod),
           'nullable', NOT a.attnotnull,
           'default', CASE WHEN a.attgenerated = '' THEN pg_get_expr(d.adbin, d.adrelid) END,
           'identity', CASE a.attidentity WHEN 'a' THEN 'always' WHEN 'd' THEN 'by default' END,
           'generated', CASE a.attgenerated WHEN 's' THEN 'stored' WHEN 'v' THEN 'virtual' END,
           'generation', CASE WHEN a.attgenerated <> '' THEN pg_get_expr(d.adbin, d.adrelid) END,
           'collation', CASE WHEN a.attcollation <> t.typcollation THEN co.collname END
         )) || jsonb_build_object('default', CASE WHEN a.attgenerated = ''
                                                  THEN pg_get_expr(d.adbin, d.adrelid) END)
         ) AS columns
  FROM rel r
  JOIN pg_attribute a ON a.attrelid = r.oid AND a.attnum > 0 AND NOT a.attisdropped
  JOIN pg_type t ON t.oid = a.atttypid
  LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
  LEFT JOIN pg_collation co ON co.oid = a.attcollation
  GROUP BY r.oid
),
con AS (
  SELECT r.oid AS relid, c.*, to_jsonb(c) AS raw,
         ARRAY(SELECT a.attname FROM unnest(c.conkey) WITH ORDINALITY k(attnum, ord)
               JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
               ORDER BY k.ord) AS cols,
         ARRAY(SELECT a.attname FROM unnest(c.confkey) WITH ORDINALITY k(attnum, ord)
               JOIN pg_attribute a ON a.attrelid = c.confrelid AND a.attnum = k.attnum
               ORDER BY k.ord) AS refcols
  FROM rel r
  JOIN pg_constraint c ON c.conrelid = r.oid
  -- FKs para tabelas particionadas geram cópias internas com conparentid <> 0.
  WHERE COALESCE((to_jsonb(c) ->> 'conparentid')::oid, 0) = 0
),
idx AS (
  SELECT r.oid AS relid, ic.relname AS name, i.indisunique, i.indisprimary, i.indisvalid,
         i.indexrelid, i.indrelid, i.indpred, i.indexprs,
         COALESCE((to_jsonb(i) ->> 'indnkeyatts')::int, i.indnatts) AS nkey, i.indnatts,
         am.amname,
         EXISTS (SELECT 1 FROM unnest(i.indkey) k WHERE k = 0) AS has_expr,
         ARRAY(SELECT a.attname FROM unnest(i.indkey) WITH ORDINALITY k(attnum, ord)
               JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
               WHERE k.ord <= COALESCE((to_jsonb(i) ->> 'indnkeyatts')::int, i.indnatts)
               ORDER BY k.ord) AS keycols,
         EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = i.indexrelid
                 AND c.conrelid = i.indrelid AND c.contype IN ('p', 'u', 'x')) AS backs_constraint
  FROM rel r
  JOIN pg_index i ON i.indrelid = r.oid
  JOIN pg_class ic ON ic.oid = i.indexrelid
  JOIN pg_am am ON am.oid = ic.relam
),
tables AS (
  SELECT r.qname, jsonb_build_object(
    'columns', COALESCE(cl.columns, '{}'::jsonb),
    'primary_key', COALESCE((SELECT to_jsonb(c.cols) FROM con c
                             WHERE c.relid = r.oid AND c.contype = 'p'), '[]'::jsonb),
    'unique_keys', COALESCE((
       SELECT jsonb_object_agg(k.name, k.cols) FROM (
         SELECT c.conname AS name, to_jsonb(c.cols) AS cols FROM con c
         WHERE c.relid = r.oid AND c.contype = 'u'
         UNION ALL
         -- Índices únicos válidos, globais e só de colunas também impõem unicidade.
         SELECT x.name, to_jsonb(x.keycols) FROM idx x
         WHERE x.relid = r.oid AND x.indisunique AND NOT x.indisprimary AND x.indisvalid
           AND NOT x.backs_constraint AND x.indpred IS NULL AND NOT x.has_expr) k
     ), '{}'::jsonb),
    'foreign_keys', COALESCE((
       SELECT jsonb_object_agg(c.conname, jsonb_build_object(
         'columns', to_jsonb(c.cols),
         'target', (SELECT format('%I.%I', n.nspname, t.relname) FROM pg_class t
                    JOIN pg_namespace n ON n.oid = t.relnamespace WHERE t.oid = c.confrelid),
         'target_columns', to_jsonb(c.refcols),
         'match', CASE c.confmatchtype WHEN 'f' THEN 'FULL' WHEN 'p' THEN 'PARTIAL' ELSE 'SIMPLE' END,
         'on_update', CASE c.confupdtype WHEN 'a' THEN 'NO ACTION' WHEN 'r' THEN 'RESTRICT'
                      WHEN 'c' THEN 'CASCADE' WHEN 'n' THEN 'SET NULL' ELSE 'SET DEFAULT' END,
         'on_delete', CASE c.confdeltype WHEN 'a' THEN 'NO ACTION' WHEN 'r' THEN 'RESTRICT'
                      WHEN 'c' THEN 'CASCADE' WHEN 'n' THEN 'SET NULL' ELSE 'SET DEFAULT' END,
         'deferrable', c.condeferrable,
         'validated', c.convalidated,
         'enforced', COALESCE((c.raw ->> 'conenforced')::boolean, true)))
       FROM con c WHERE c.relid = r.oid AND c.contype = 'f'), '{}'::jsonb),
    'indexes', COALESCE((
       SELECT jsonb_object_agg(x.name, jsonb_strip_nulls(jsonb_build_object(
         'columns', (SELECT jsonb_agg(pg_get_indexdef(x.indexrelid, k, true) ORDER BY k)
                     FROM generate_series(1, x.nkey) k),
         'include', (SELECT jsonb_agg(pg_get_indexdef(x.indexrelid, k, true) ORDER BY k)
                     FROM generate_series(x.nkey + 1, x.indnatts) k),
         'unique', x.indisunique,
         'primary', x.indisprimary,
         'valid', x.indisvalid,
         'method', x.amname,
         'predicate', pg_get_expr(x.indpred, x.indrelid),
         'definition', pg_get_indexdef(x.indexrelid))))
       FROM idx x WHERE x.relid = r.oid), '{}'::jsonb),
    'checks', COALESCE((
       SELECT jsonb_object_agg(c.conname, jsonb_build_object(
         'kind', CASE c.contype WHEN 'c' THEN 'check' ELSE 'exclusion' END,
         'definition', pg_get_constraintdef(c.oid, true),
         'validated', c.convalidated,
         'enforced', COALESCE((c.raw ->> 'conenforced')::boolean, true)))
       FROM con c WHERE c.relid = r.oid AND c.contype IN ('c', 'x')), '{}'::jsonb),
    'triggers', COALESCE((
       SELECT jsonb_object_agg(tg.tgname, jsonb_build_object(
         'definition', pg_get_triggerdef(tg.oid, true),
         'enabled', tg.tgenabled <> 'D'))
       FROM pg_trigger tg WHERE tg.tgrelid = r.oid AND NOT tg.tgisinternal), '{}'::jsonb)
  ) || CASE WHEN r.relkind = 'p' THEN '{"partitioned": true}'::jsonb ELSE '{}'::jsonb END
    || CASE WHEN r.relkind = 'f' THEN '{"foreign_table": true}'::jsonb ELSE '{}'::jsonb END
    || CASE WHEN r.relrowsecurity THEN '{"row_security": true}'::jsonb ELSE '{}'::jsonb END
    AS body
  FROM rel r
  LEFT JOIN cols cl ON cl.oid = r.oid
)
SELECT jsonb_pretty(jsonb_build_object(
  'format', 1,
  'complete', true,
  'scope', jsonb_build_object(
    'project', p.project,
    'environment', p.environment,
    'engine', 'postgresql',
    'instance', p.instance,
    'database', current_database(),
    'schemas', COALESCE(to_jsonb(p.only_schemas), '["(todos os esquemas de usuário)"]'::jsonb),
    'visibility', current_user),
  'server_version', current_setting('server_version'),
  'tables', COALESCE((SELECT jsonb_object_agg(t.qname, t.body) FROM tables t), '{}'::jsonb)))
FROM params p;
COMMIT;
