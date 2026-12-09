# ADR-0003 Skill para entrega de tickets

- **Estado** Aprovado
- **Data da decisão** 2026-12-09
- **Escopo** Divisão entre investigação e entrega de software no projeto Panan

## Contexto

A Panan investiga código e banco e confronta evidências com decisões do projeto. Uma demanda de implementação precisa também de isolamento Git, aprovação do plano, testes, QA pelo fluxo de uso, revisão independente e preparação do PR.

## Decisão

O projeto oferece uma skill complementar que usa o ticket como a própria demanda. A skill segue o fluxo do ticket ao PR descrito pelo responsável do projeto. O agente isola o trabalho, propõe o plano, implementa e reúne evidência. O engenheiro decide sobre o plano e as escolhas do projeto, faz a revisão final e realiza o merge. [Panan Ticket](../../panan-ticket/SKILL.md)

A implementação usa um pacote Agent Skills independente chamado `panan-ticket`. Se aparecer uma questão de ORM, SQL ou catálogo, o fluxo pode usar a Panan de investigação dentro do acesso autorizado. A consulta e o registro de decisões seguem o [ADR-0002](0002-registro-de-investigacoes-e-decisoes.md).

## Consequências

É possível instalar e invocar cada skill conforme o trabalho. A entrega de um ticket inclui evidência de testes e QA e uma revisão em sessão nova sobre a versão entregue. Se o ambiente carecer dos recursos para essa revisão, a pendência fica explícita na entrega local.

Revisite a divisão se o uso mostrar que as duas skills são acionadas para os mesmos pedidos e duplicam verificações.
