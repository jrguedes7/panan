# ADR-0008 Reusar a revisão quando o catálogo permanecer igual

- **Estado** Aprovado
- **Data da decisão** 2026-12-09
- **Escopo** Histórico de leituras do catálogo

## Contexto

A Panan relê o catálogo em cada investigação autorizada. A criação de uma revisão mesmo quando o esquema não muda duplica artefatos e torna mais difícil localizar a última mudança de estrutura.

## Decisão

A primeira leitura completa cria a linha de base. As leituras completas seguintes comparam o mesmo escopo e criam revisão apenas quando os metadados comparados mudam. Uma leitura sem diferenças conserva a revisão existente e registra a data da observação em `last_reading.json`. A proteção da linha de base continua valendo quando faltam objetos ou a leitura está incompleta. [ADR-0001](0001-preservar-linha-de-base.md)

## Consequências

O número da revisão identifica mudanças no catálogo e a data da leitura indica quando ele foi consultado. As revisões publicadas continuam imutáveis. Uma mudança na opção de guardar definições em texto passa a valer na próxima revisão criada a partir de uma mudança no catálogo. [ADR-0007](0007-resumir-definicoes-sql-no-historico.md)

Revisite a decisão se houver um requisito de auditoria que exija arquivar cada coleta com o conteúdo integral.
