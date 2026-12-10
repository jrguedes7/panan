# ADR-0001 Preservar a linha de base do catálogo

- **Estado** Aprovado
- **Data do registro** 2026-12-09
- **Escopo** Publicação de revisões do catálogo na Panan
- **Complementado por** [ADR-0009](0009-comparar-restricoes-sqlite-com-nomes-gerados.md)

## Contexto

Um objeto pode deixar de aparecer quando muda a permissão da conta, o conjunto de esquemas visíveis ou o banco consultado. Uma coleta que falha pode produzir um catálogo parcial. Comparar revisões nesses casos pode fazer objetos parecerem removidos e levar a uma recomendação incorreta.

## Decisão

A Panan compara leituras completas da mesma origem e cobertura. Quando uma coleta é parcial ou inacessível, a última revisão confiável continua como linha de base. Se um objeto da base deixa de aparecer, uma nova revisão depende da confirmação do banco, da visibilidade e da mudança real de esquema. Uma migration ou DDL autorizado pode sustentar essa confirmação.

O publicador exige uma coleta completa e reserva `--permitir-reducao` para reduções confirmadas. Uma leitura sem tabelas exige `--permitir-vazio`, além de `--permitir-reducao` quando também reduz a base. [Implementação](../../panan/scripts/mapa.py) · [Procedimento de catálogo](../../panan/references/catalogo.md)

## Consequências

Uma alteração de visibilidade fica pendente de verificação e a última comparação confiável continua disponível. Uma remoção legítima exige corroborar a causa antes de avançar o histórico. A investigação pode continuar com evidências de código e DDL, indicando a cobertura disponível.

Revisite esta decisão se os coletores passarem a comprovar diretamente a identidade e a equivalência da cobertura entre revisões.
