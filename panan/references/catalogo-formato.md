# Formato portátil do catálogo

O utilitário recebe uma coleta feita **nesta invocação**. O objeto abaixo ilustra o contrato. A chave de cada tabela é um nome qualificado estável. Quando um identificador contém ponto, preserve a citação do componente para evitar colisões. Nomes de restrições sem identificador estável podem ser derivados de sua definição, preservando a ordem das colunas. Mantenha a mesma normalização entre leituras.

```json
{
  "format": 1,
  "complete": true,
  "collector": "manual/1",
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

Em `columns`, use o tipo completo (precisão, escala, comprimento), nulabilidade efetiva (`null` quando desconhecida) e expressão padrão. Anote identidade, geração e collation quando o motor as expuser. Em `unique_keys`, inclua apenas chaves únicas globais e efetivas de colunas simples, inclusive índices válidos que de fato impõem essa unicidade. Um índice parcial, prefixado ou por expressão pede análise própria. Em `indexes`, conserve colunas na ordem, expressões, predicado, unicidade, colunas incluídas e método conforme o motor. Em `checks`, guarde definições e estado. Mantenha o estado de validação (`validated`) ou ativação (`enforced`) nas FKs quando aplicável. Use `period: true` em FK temporal e `problem` com o motivo quando o motor rejeitar a FK. Se o destino não puder ser descrito por colunas existentes, guarde a FK em `invalid_foreign_keys`, com os mesmos campos. Campos adicionais dentro de uma tabela, como `triggers`, `row_security` ou `ddl`, também entram na comparação. Em `triggers`, `policies` e `partitions`, associe cada nome a um objeto com o texto SQL em `definition`, que o utilitário resume antes de gravar. Campos adicionais no nível do documento, como `notes`, `collector` e `server_version`, são guardados mas não comparados. Mude `collector` quando alterar o que é lido ou a forma do texto, para que o utilitário avise sobre diferenças vindas da leitura.
