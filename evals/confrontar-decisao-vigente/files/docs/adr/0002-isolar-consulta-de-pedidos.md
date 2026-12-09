# ADR-0002 Isolar buscas de pedidos por organização

**Status** Aprovado e vigente.

**Substitui** [ADR-0001](0001-cliente-como-escopo.md).

## Contexto

Mais de uma organização pode usar o mesmo código de cliente. Uma busca por esse código pode selecionar pedidos de organizações distintas.

## Decisão

Incluir na própria consulta os filtros por `organizacao_id` e `cliente_id`. Vincular o valor de `organizacao_id` à organização autenticada.
