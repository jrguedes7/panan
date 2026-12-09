# Coleta, histórico e grafo

## Fazer uma nova leitura

Use o driver, cliente ou conector já disponível no projeto, com sessão dedicada de leitura e tempo limite. Confirme ambiente, banco e escopo por metadados. Use a autenticação configurada no cliente e mantenha senhas e tokens fora dos argumentos, arquivos de histórico e respostas. Descubra os objetos visíveis dentro do escopo escolhido em cada chamada. Para "todos os esquemas de usuário", guarde esse seletor estável e reenumere os esquemas a cada leitura. Sempre que o motor permitir, faça as consultas de catálogo na mesma transação de leitura consistente.

Antes de escrever consultas próprias, use as ferramentas da pasta `scripts/`, que já produzem o formato portátil abaixo. Elas evitam os erros mais comuns: colunas de FK composta fora de ordem, índice parcial tratado como chave única e PK anulável no SQLite.

| Motor | Ferramenta pronta | Como executar |
|---|---|---|
| PostgreSQL 12+ | `scripts/catalogo_postgresql.sql` | Preencha `params` em uma cópia e use uma sessão dedicada, por exemplo `psql "service=catalogo_leitura" -X -q -v ON_ERROR_STOP=1 -At -f catalogo_postgresql.sql`. |
| MySQL 8.0.16+ | `scripts/catalogo_mysql.sql` | Preencha `sel` em uma cópia e use uma sessão dedicada, por exemplo `mysql --login-path=catalogo_leitura -N -B -r BANCO < catalogo_mysql.sql` em um shell com redirecionamento de entrada, ou rode o arquivo pelo cliente disponível. Para MariaDB, use a coleta de catálogo abaixo, conferindo a compatibilidade com a versão. |
| SQLite | `scripts/coletar_sqlite.py` | `python coletar_sqlite.py arquivo.db --projeto P --ambiente E`. Abre o banco somente para leitura. O resultado vai à saída padrão. Com `--saida`, o arquivo de saída deve ser novo. |
| SQL Server e outros | — | Siga a tabela abaixo e monte o mesmo formato. |

Capture o resultado em memória quando possível. Caso precise de um arquivo intermediário, grave-o em diretório temporário privado, fora do repositório, com um nome novo. Os coletores podem devolver DDL, defaults, predicados e corpos de triggers com literais sensíveis. Antes de publicar, reveja esses campos, parâmetros de consultas e identificadores. Substitua valores sensíveis por um marcador estável, por exemplo `[omitido]`, e use a mesma regra nas próximas leituras. Registre a cobertura da comparação quando algum valor for omitido. Mantenha apenas o catálogo preparado para o histórico e o recorte suficiente para o caso.

No SQLite, a identidade de instância padrão deriva do caminho resolvido do arquivo. Uma mudança de caminho cria um escopo novo. Para retomar uma linha de base antiga, confira a origem em `mapa.py escopos` e informe a instância e o banco registrados com `--instancia` e `--banco`. Use a mesma combinação entre cópias apenas se elas representarem as revisões do mesmo banco lógico.

Se a coleta falhar por versão ou permissão, registre o erro e tente as fontes abaixo que estejam disponíveis. Preserve a última base confiável até obter uma leitura completa.

| Motor | Onde obter a estrutura |
|---|---|
| PostgreSQL | Consulte pg_namespace, pg_class, pg_attribute, pg_attrdef, pg_constraint e pg_index. Para FKs, emparelhe conkey e confkey por posição. Capture expressões, predicados, validação de constraints e ações referenciais. |
| MySQL/MariaDB | Use information_schema.TABLES, COLUMNS, TABLE_CONSTRAINTS, KEY_COLUMN_USAGE, REFERENTIAL_CONSTRAINTS e STATISTICS. Ordene as partes da FK por ORDINAL_POSITION e as do índice por SEQ_IN_INDEX. Consulte também checks quando disponíveis na versão. |
| SQL Server | Use sys.schemas, sys.tables, sys.columns, sys.types, sys.foreign_key_columns, sys.foreign_keys, sys.key_constraints, sys.indexes e sys.index_columns. Inclua defaults e checks. Diferencie coluna-chave, coluna incluída, índice filtrado e FK desabilitada ou não confiável. |
| SQLite | Para arquivo existente, abra em modo somente leitura. Consulte database_list, sqlite_schema, table_xinfo, foreign_key_list, index_list e index_xinfo. Agrupe a FK por id e ordene por seq. Destino de FK omitido referencia a PK ordenada do pai. Use o DDL para recuperar checks, expressões e predicados. Considere as particularidades de nulabilidade de PK em tabelas rowid, STRICT e WITHOUT ROWID. |

Para outro motor, use o catálogo equivalente. Registre o alcance real da conta e os objetos suportados. As consultas prontas só conhecem o catálogo visível na sessão. Mudanças de papéis ou permissões podem alterar essa visibilidade com o mesmo nome de usuário. Use coleções vazias para ausência verificada. Se uma consulta necessária falhar, retornar linhas truncadas ou houver perda de visibilidade conhecida, marque a coleta como parcial e preserve a linha de base.

## Formato portátil

O utilitário recebe uma coleta feita **nesta invocação**. O objeto abaixo ilustra o contrato. A chave de cada tabela é um nome qualificado estável. Quando um identificador contém ponto, preserve a citação do componente para evitar colisões. Nomes de restrições sem identificador estável podem ser derivados de sua definição, preservando a ordem das colunas. Mantenha a mesma normalização entre leituras.

```json
{
  "format": 1,
  "complete": true,
  "scope": {
    "project": "catalogo",
    "environment": "teste",
    "engine": "postgresql",
    "instance": "local-a",
    "database": "catalogo_test",
    "schemas": ["public"],
    "visibility": "leitor-catalogo"
  },
  "tables": {
    "public.item": {
      "columns": {
        "id": {"type": "integer", "nullable": false, "default": null}
      },
      "primary_key": ["id"],
      "unique_keys": {},
      "foreign_keys": {},
      "indexes": {"item_pkey": {"columns": ["id"], "unique": true}},
      "checks": {}
    },
    "public.foto": {
      "columns": {
        "item_id": {"type": "integer", "nullable": true, "default": null}
      },
      "primary_key": [],
      "unique_keys": {},
      "foreign_keys": {
        "foto_item_fk": {
          "columns": ["item_id"], "target": "public.item", "target_columns": ["id"],
          "match": "SIMPLE", "on_delete": "SET NULL", "on_update": "NO ACTION"
        }
      },
      "indexes": {},
      "checks": {}
    }
  }
}
```

Em `columns`, use o tipo completo (precisão, escala, comprimento), nulabilidade efetiva (`null` quando desconhecida) e expressão padrão. Anote identidade, geração e collation quando o motor as expuser. Em `unique_keys`, inclua apenas chaves únicas globais e efetivas de colunas simples, inclusive índices válidos que de fato impõem essa unicidade. Um índice parcial, prefixado ou por expressão pede análise própria. Em `indexes`, conserve colunas na ordem, expressões, predicado, unicidade, colunas incluídas e método conforme o motor. Em `checks`, guarde definições e estado. Mantenha o estado de validação (`validated`) ou ativação (`enforced`) nas FKs quando aplicável. Campos adicionais dentro de uma tabela, como `triggers`, `row_security` ou `ddl`, também entram na comparação. Campos adicionais no nível do documento, como `notes` e `server_version`, são guardados mas não comparados.

## Publicar e interpretar

Execute `python <pasta-da-skill>/scripts/mapa.py <catalogo-revisado.json> <pasta-de-historico>` com Python 3.8+ e biblioteca padrão. Escolha um diretório privado e persistente fora da instalação e do controle de versão. Se usar `.panan/historico` na raiz do projeto, confira a exclusão no Git antes da publicação. Para manter a continuidade, reutilize o caminho já configurado nas próximas chamadas, inclusive caminhos da versão anterior. O utilitário deriva uma pasta da identidade do escopo e publica os arquivos abaixo.

- `catalog.json` com o esquema normalizado, incluindo PKs, FKs e índices.
- `graph.mmd` com nós por tabela e setas de filho para pai. As arestas mostram o nome da FK, os pares ordenados de colunas, os dois limites de cardinalidade e o que falta verificar. Inclua o trecho relevante em um bloco Mermaid quando o cliente puder renderizá-lo.
- `changes.json` com a revisão anterior, caminhos dos campos e valores antes/depois, mais um `summary` com tabelas adicionadas, que deixaram de aparecer, alteradas e possíveis renomeações. Um baseline nulo significa primeira observação. Uma lista vazia com baseline significa que a nova leitura não encontrou diferenças na estrutura coberta.

Outros comandos do mesmo utilitário:

| Comando | Para que serve |
|---|---|
| `mapa.py escopos <historico>` | Lista as identidades de escopo já registradas. Rode antes da primeira publicação de um alvo e repita exatamente o escopo existente quando for o mesmo banco. |
| `mapa.py recorte <revisao-ou-catalogo.json> --tabela T [--tabela U] [--profundidade 1]` | Imprime o subgrafo Mermaid em torno das tabelas do caso; as tabelas em foco ficam destacadas. |
| `mapa.py html <revisao-ou-catalogo.json> --saida <novo-arquivo.html>` | Exporta o grafo navegável para abrir no navegador sem internet. |

O utilitário preserva a linha de base se uma tabela, coluna, parte da PK, FK, chave única, índice, check ou trigger deixar de aparecer. Use `--permitir-reducao` depois de confirmar o alvo, a visibilidade e a alteração de esquema. Uma leitura sem tabelas precisa de `--permitir-vazio` e também de `--permitir-reducao` se eliminar objetos da base. O utilitário avisa quando a primeira revisão tem um histórico do mesmo projeto e banco com outra identidade.

Com outro runtime, reproduza o mesmo procedimento com arquivos UTF-8, identificadores estáveis e comparação estrutural. Preserve o snapshot anterior até concluir a nova coleta e a publicação do conjunto. Se duas publicações disputarem a mesma revisão, refaça a leitura antes de tentar de novo para preservar a ordem de observação. Informe quando não houver armazenamento persistente.

### Ler a cardinalidade no grafo

A seta aponta do filho para o pai. `pais por filho` e `filhos por pai` explicitam a direção de cada limite. A PK aparece no nó e cada FK composta apresenta os pares de colunas na ordem declarada.

| Notação | Leitura |
|---|---|
| `1` | Exatamente um. Para pais por filho, requer FK ativa e validada, origem obrigatória e alvo único. |
| `0..1` | Até um. Na direção filho para pai, o zero contempla tanto uma FK opcional quanto uma FK cuja garantia de existência está por verificar. O rótulo da relação indica o motivo quando a garantia estiver por verificar. |
| `0..N` ou `1..N` | Vários são possíveis. Alguns esquemas MySQL permitem referenciar no pai uma chave sem unicidade. |
| `0..?`, `1..?` ou `?..1` | O `?` indica o limite sem evidência suficiente. Por exemplo, um alvo fora da coleta tem unicidade por verificar. |

A unicidade efetiva das colunas de origem limita a um filho por pai. Uma chave única contida nas colunas de origem já basta. Outros checks, triggers e regras da aplicação podem impor limites adicionais. Numa tabela associativa, mantenha o nó e ambas as FKs. Verifique a unicidade do par antes de afirmar que o mesmo vínculo só pode ocorrer uma vez.

O grafo descreve o que a estrutura do catálogo permite afirmar. Para vínculos do ORM e hipóteses por convenção, acrescente arestas tracejadas na apresentação do caso, rotuladas com a origem e a confiança. Para amostras, informe a chave sem valores pessoais, o tamanho e o alcance observado. Mantenha essas evidências fora das FKs declaradas no snapshot.

Um objeto que deixou de aparecer é uma diferença de visibilidade até confirmar escopo e permissões. Uma remoção junto de uma adição também pode ser uma renomeação. Para afirmar o motivo, confronte com uma migration, DDL ou histórico autorizado.

## Visualizar o grafo em HTML

Use o comando `html` com a pasta de uma revisão ou um catálogo JSON e um caminho novo em um diretório privado. Abra o arquivo gerado diretamente no navegador. O HTML inclui os controles e os dados necessários para navegar offline.

Da raiz do projeto Panan, substitua `ESCOPO` pelo diretório do seu catálogo e escolha um arquivo de saída ainda inexistente. Use um destino privado, fora do controle de versão.

```sh
python panan/scripts/mapa.py html ".panan/historico/ESCOPO/000000000002" --saida ".panan/grafo-revisao-2.html"
```

O `catalog.json` da revisão escolhida alimenta o estado atual do grafo. O `changes.json` da mesma revisão indica a base anterior e fornece os valores antes e depois de cada mudança exibida. Sem o relatório de alterações, o HTML abre o grafo da leitura escolhida sem comparação entre revisões.

- Busque pelo nome da tabela ou da coluna e selecione uma tabela na lista ou no grafo.
- Use **Profundidade** para escolher de zero a três vínculos a partir da tabela selecionada. As setas saem da tabela filha e apontam para a tabela referenciada. O painel **Vínculos do recorte** mostra os pares de colunas e a cardinalidade nos dois sentidos.
- Com `changes.json` ao lado do `catalog.json` da revisão, filtre a lista por tabelas modificadas ou adicionadas. O painel **Alterações da revisão** também mostra tabelas, colunas e FKs que deixaram de aparecer. Tipos, nulabilidade e detalhes de FKs podem ser comparados lado a lado com os valores anteriores.

Um catálogo parcial pode ser navegado, com indicação de que a comparação exige uma leitura completa. O HTML leva nomes, chaves e outras informações estruturais do banco, incluindo as diferenças exibidas. Guarde-o junto dos artefatos privados da investigação. Definições SQL brutas, valores padrão e registros do banco ficam fora do arquivo.
