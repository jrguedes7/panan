# ADR-0007 Resumir definições SQL no histórico

- **Estado** Aprovado
- **Data da decisão** 2026-12-09
- **Escopo** Publicação de catálogos e diferenças de esquema
- **Complementado por** [ADR-0009](0009-comparar-restricoes-sqlite-com-nomes-gerados.md)

## Contexto

Definições de tabelas, triggers, checks, colunas geradas e índices podem conter literais sensíveis. A Panan precisa comparar essas definições ao longo do tempo e registrar que houve mudança.

## Decisão

O publicador usa resumos SHA-256 para comparar e guardar as definições SQL cobertas. A opção `--manter-definicoes` serve para uma revisão nova que precise guardar o texto integral em destino privado e autorizado. A comparação e o relatório continuam usando resumos. Revisões antigas permanecem como foram gravadas.

## Consequências

O histórico preserva mudanças estruturais com menos texto SQL. O catálogo continua sendo metadado privado. Valores padrão e nomes de objetos podem revelar informações. No SQLite, a expressão de um CHECK sem nome pode aparecer como chave no catálogo histórico. O HTML oculta esse nome gerado. [Referência do catálogo](../../panan/references/catalogo.md)

Revisite a decisão quando o projeto precisar inspecionar diferenças semânticas dessas definições ou mudar o modo de guardar o histórico.
