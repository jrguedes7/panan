# Coleta sem um coletor compatível

Siga a [leitura autorizada e consistente](catalogo.md#fazer-uma-nova-leitura) e monte o [formato portátil](catalogo-formato.md). Registre o alcance real da conta e marque a coleta como parcial quando um objeto necessário não puder ser consultado.

## PostgreSQL

Consulte `pg_namespace`, `pg_class`, `pg_attribute`, `pg_attrdef`, `pg_constraint`, `pg_index`, `pg_policy` e `pg_inherits`. Fixe `search_path` em `pg_catalog, pg_temp` na transação, para não chamar funções homônimas de outros esquemas. Para FKs, emparelhe `conkey` e `confkey` por posição. Capture expressões, predicados, validação de constraints e ações referenciais.

## MySQL e MariaDB

Use `information_schema.TABLES`, `COLUMNS`, `TABLE_CONSTRAINTS`, `KEY_COLUMN_USAGE`, `REFERENTIAL_CONSTRAINTS` e `STATISTICS`. Ordene as partes da FK por `ORDINAL_POSITION` e as do índice por `SEQ_IN_INDEX`. Consulte checks quando disponíveis na versão. O catálogo expõe os objetos sobre os quais a conta tem algum privilégio. Compare a primeira leitura restrita com uma fonte autorizada, como as migrations.

## SQL Server

Use `sys.schemas`, `sys.tables`, `sys.columns`, `sys.types`, `sys.foreign_key_columns`, `sys.foreign_keys`, `sys.key_constraints`, `sys.indexes` e `sys.index_columns`. Inclua defaults e checks. Diferencie coluna-chave, coluna incluída, índice filtrado e FK desabilitada ou não confiável.

## SQLite

Para um arquivo existente, abra em modo somente leitura. Consulte `database_list`, `sqlite_schema`, `table_xinfo`, `foreign_key_list`, `index_list` e `index_xinfo`. Agrupe FKs por `id` e ordene por `seq`. Destino omitido referencia a PK ordenada do pai. Use o DDL para recuperar checks, expressões e predicados. Confira a nulabilidade da PK em tabelas rowid, STRICT e WITHOUT ROWID.

Para outro motor, use o catálogo equivalente e declare quais objetos foram cobertos.
