-- Catálogo MySQL (8.0.16+) no formato portátil 1, em um único documento JSON.
-- Consulta apenas information_schema. Edite os literais marcados em uma cópia.
-- Use uma sessão dedicada e um perfil local de autenticação do cliente:
--   mysql --login-path=catalogo_leitura -N -B -r BANCO < catalogo_mysql.sql
-- MariaDB: troque MAX_EXECUTION_TIME por max_statement_time e confira CHECK_CONSTRAINTS.
-- O MySQL impõe FKs conforme a variável de sessão foreign_key_checks de quem escreve; o
-- catálogo registra a FK declarada, não essa configuração.
-- O information_schema mostra só objetos com algum privilégio da conta. Aqui, complete: true
-- indica que a consulta terminou; confira a cobertura antes da primeira publicação.
SET SESSION group_concat_max_len = 16777216;  -- evita truncar listas longas de colunas
SET SESSION MAX_EXECUTION_TIME = 60000;
START TRANSACTION READ ONLY;
WITH
sel AS (
  SELECT 'PROJETO' AS project,       -- identificador estável do projeto
         'AMBIENTE' AS environment,  -- ex.: local, teste, homologacao, producao
         'INSTANCIA' AS instance,    -- nome lógico do servidor, sem credenciais
         DATABASE() AS db            -- esquema lido; troque por 'nome' para ler outro
),
tb AS (
  SELECT t.TABLE_SCHEMA AS s, t.TABLE_NAME AS t,
         CONCAT(IF(t.TABLE_SCHEMA LIKE '%.%' OR t.TABLE_SCHEMA LIKE '%"%',
                   CONCAT('"', REPLACE(t.TABLE_SCHEMA, '"', '""'), '"'), t.TABLE_SCHEMA), '.',
                IF(t.TABLE_NAME LIKE '%.%' OR t.TABLE_NAME LIKE '%"%',
                   CONCAT('"', REPLACE(t.TABLE_NAME, '"', '""'), '"'), t.TABLE_NAME)) AS qname,
         t.ENGINE AS engine
  FROM information_schema.TABLES t JOIN sel ON t.TABLE_SCHEMA = sel.db
  WHERE t.TABLE_TYPE = 'BASE TABLE'
),
cols AS (
  SELECT c.TABLE_SCHEMA AS s, c.TABLE_NAME AS t,
         JSON_OBJECTAGG(c.COLUMN_NAME, JSON_OBJECT(
           'type', c.COLUMN_TYPE,
           'nullable', CAST(IF(c.IS_NULLABLE = 'YES', 'true', 'false') AS JSON),
           'default', c.COLUMN_DEFAULT,
           'extra', NULLIF(c.EXTRA, ''),
           'generation', NULLIF(c.GENERATION_EXPRESSION, ''),
           'collation', c.COLLATION_NAME)) AS j
  FROM information_schema.COLUMNS c JOIN sel ON c.TABLE_SCHEMA = sel.db
  GROUP BY c.TABLE_SCHEMA, c.TABLE_NAME
),
pk AS (
  SELECT k.TABLE_SCHEMA AS s, k.TABLE_NAME AS t,
         CAST(CONCAT('[', GROUP_CONCAT(JSON_QUOTE(k.COLUMN_NAME)
                                       ORDER BY k.ORDINAL_POSITION SEPARATOR ','), ']') AS JSON) AS j
  FROM information_schema.KEY_COLUMN_USAGE k JOIN sel ON k.TABLE_SCHEMA = sel.db
  WHERE k.CONSTRAINT_NAME = 'PRIMARY'
  GROUP BY k.TABLE_SCHEMA, k.TABLE_NAME
),
idx_parts AS (
  SELECT x.TABLE_SCHEMA AS s, x.TABLE_NAME AS t, x.INDEX_NAME AS n,
         MIN(x.NON_UNIQUE) AS non_unique, MAX(x.INDEX_TYPE) AS method, MAX(x.IS_VISIBLE) AS visible,
         SUM(x.SUB_PART IS NOT NULL OR x.COLUMN_NAME IS NULL) AS irregular,
         CAST(CONCAT('[', GROUP_CONCAT(JSON_QUOTE(CASE
                WHEN x.COLUMN_NAME IS NULL THEN CONCAT('(', x.EXPRESSION, ')')
                WHEN x.SUB_PART IS NOT NULL THEN CONCAT(x.COLUMN_NAME, '(', x.SUB_PART, ')')
                ELSE x.COLUMN_NAME END) ORDER BY x.SEQ_IN_INDEX SEPARATOR ','), ']') AS JSON) AS parts,
         CAST(CONCAT('[', GROUP_CONCAT(IF(x.COLLATION = 'D', 'true', 'false')
                                       ORDER BY x.SEQ_IN_INDEX SEPARATOR ','), ']') AS JSON) AS descending
  FROM information_schema.STATISTICS x JOIN sel ON x.TABLE_SCHEMA = sel.db
  GROUP BY x.TABLE_SCHEMA, x.TABLE_NAME, x.INDEX_NAME
),
uk AS (
  -- No MySQL um índice único é a própria chave única; prefixos e expressões ficam de fora.
  SELECT s, t, JSON_OBJECTAGG(n, parts) AS j
  FROM idx_parts WHERE non_unique = 0 AND n <> 'PRIMARY' AND irregular = 0
  GROUP BY s, t
),
ix AS (
  SELECT s, t, JSON_OBJECTAGG(n, JSON_OBJECT(
           'columns', parts,
           'unique', CAST(IF(non_unique = 0, 'true', 'false') AS JSON),
           'primary', CAST(IF(n = 'PRIMARY', 'true', 'false') AS JSON),
           'visible', CAST(IF(visible = 'YES', 'true', 'false') AS JSON),
           'method', method,
           'descending', descending)) AS j
  FROM idx_parts GROUP BY s, t
),
fk_parts AS (
  SELECT k.TABLE_SCHEMA AS s, k.TABLE_NAME AS t, k.CONSTRAINT_NAME AS n,
         MAX(k.REFERENCED_TABLE_SCHEMA) AS rs, MAX(k.REFERENCED_TABLE_NAME) AS rt,
         CAST(CONCAT('[', GROUP_CONCAT(JSON_QUOTE(k.COLUMN_NAME)
                                       ORDER BY k.ORDINAL_POSITION SEPARATOR ','), ']') AS JSON) AS src,
         CAST(CONCAT('[', GROUP_CONCAT(JSON_QUOTE(k.REFERENCED_COLUMN_NAME)
                                       ORDER BY k.ORDINAL_POSITION SEPARATOR ','), ']') AS JSON) AS dst
  FROM information_schema.KEY_COLUMN_USAGE k JOIN sel ON k.TABLE_SCHEMA = sel.db
  WHERE k.REFERENCED_TABLE_NAME IS NOT NULL
  GROUP BY k.TABLE_SCHEMA, k.TABLE_NAME, k.CONSTRAINT_NAME
),
fk AS (
  SELECT f.s, f.t, JSON_OBJECTAGG(f.n, JSON_OBJECT(
           'columns', f.src,
           'target', CONCAT(IF(f.rs LIKE '%.%' OR f.rs LIKE '%"%',
                               CONCAT('"', REPLACE(f.rs, '"', '""'), '"'), f.rs), '.',
                            IF(f.rt LIKE '%.%' OR f.rt LIKE '%"%',
                               CONCAT('"', REPLACE(f.rt, '"', '""'), '"'), f.rt)),
           'target_columns', f.dst,
           'match', r.MATCH_OPTION,
           'on_update', r.UPDATE_RULE,
           'on_delete', r.DELETE_RULE)) AS j
  FROM fk_parts f
  JOIN information_schema.REFERENTIAL_CONSTRAINTS r
    ON r.CONSTRAINT_SCHEMA = f.s AND r.TABLE_NAME = f.t AND r.CONSTRAINT_NAME = f.n
  GROUP BY f.s, f.t
),
ck AS (
  SELECT tc.TABLE_SCHEMA AS s, tc.TABLE_NAME AS t,
         JSON_OBJECTAGG(tc.CONSTRAINT_NAME, JSON_OBJECT(
           'definition', cc.CHECK_CLAUSE,
           'enforced', CAST(IF(tc.ENFORCED = 'YES', 'true', 'false') AS JSON))) AS j
  FROM information_schema.TABLE_CONSTRAINTS tc
  JOIN sel ON tc.TABLE_SCHEMA = sel.db
  JOIN information_schema.CHECK_CONSTRAINTS cc
    ON cc.CONSTRAINT_SCHEMA = tc.CONSTRAINT_SCHEMA AND cc.CONSTRAINT_NAME = tc.CONSTRAINT_NAME
  WHERE tc.CONSTRAINT_TYPE = 'CHECK'
  GROUP BY tc.TABLE_SCHEMA, tc.TABLE_NAME
),
trg AS (
  SELECT g.EVENT_OBJECT_SCHEMA AS s, g.EVENT_OBJECT_TABLE AS t,
         JSON_OBJECTAGG(g.TRIGGER_NAME, JSON_OBJECT(
           'timing', g.ACTION_TIMING, 'event', g.EVENT_MANIPULATION,
           'definition', g.ACTION_STATEMENT)) AS j
  FROM information_schema.TRIGGERS g JOIN sel ON g.EVENT_OBJECT_SCHEMA = sel.db
  GROUP BY g.EVENT_OBJECT_SCHEMA, g.EVENT_OBJECT_TABLE
)
SELECT JSON_PRETTY(JSON_OBJECT(
  'format', 1,
  'complete', CAST('true' AS JSON),
  'scope', JSON_OBJECT(
    'project', sel.project, 'environment', sel.environment, 'engine', 'mysql',
    'instance', sel.instance, 'database', sel.db, 'schemas', JSON_ARRAY(sel.db),
    'visibility', CURRENT_USER()),
  'server_version', VERSION(),
  'tables', COALESCE((
    SELECT JSON_OBJECTAGG(tb.qname, JSON_OBJECT(
      'columns', COALESCE(cols.j, JSON_OBJECT()),
      'primary_key', COALESCE(pk.j, JSON_ARRAY()),
      'unique_keys', COALESCE(uk.j, JSON_OBJECT()),
      'foreign_keys', COALESCE(fk.j, JSON_OBJECT()),
      'indexes', COALESCE(ix.j, JSON_OBJECT()),
      'checks', COALESCE(ck.j, JSON_OBJECT()),
      'triggers', COALESCE(trg.j, JSON_OBJECT()),
      'storage_engine', tb.engine))
    FROM tb
    LEFT JOIN cols ON cols.s = tb.s AND cols.t = tb.t
    LEFT JOIN pk ON pk.s = tb.s AND pk.t = tb.t
    LEFT JOIN uk ON uk.s = tb.s AND uk.t = tb.t
    LEFT JOIN fk ON fk.s = tb.s AND fk.t = tb.t
    LEFT JOIN ix ON ix.s = tb.s AND ix.t = tb.t
    LEFT JOIN ck ON ck.s = tb.s AND ck.t = tb.t
    LEFT JOIN trg ON trg.s = tb.s AND trg.t = tb.t), JSON_OBJECT())))
FROM sel;
COMMIT;
