# RFC-0001 Catálogo de investigações e decisões

- **Estado** Aprovado
- **Data da decisão** 2026-12-09
- **Resultado** [ADR-0002](../adr/0002-registro-de-investigacoes-e-decisoes.md)

## Motivação

A Panan já compara revisões sucessivas do catálogo. Queremos que, ao investigar, ela também recupere o que o projeto decidiu e confronte essa decisão com as evidências atuais. Os achados reutilizáveis precisam ficar disponíveis para a próxima investigação.

## Alternativas avaliadas

| Abordagem | Consequência |
|---|---|
| Guardar todas as investigações e decisões no Git | A busca fica centralizada, com risco de versionar evidências e metadados privados. |
| Guardar tudo em armazenamento privado | A evidência fica protegida, mas o histórico das decisões arquiteturais deixa de acompanhar as mudanças de código. |
| Guardar achados em privado e decisões aprovadas no Git | Cada tipo de registro fica no local adequado ao seu uso. A investigação contém referências às decisões e evidências consultadas. |

## Proposta aprovada

Em cada investigação, localizar decisões do projeto aplicáveis ao componente ou fluxo e confrontá-las com as evidências disponíveis. Com autorização para o projeto, registrar automaticamente em armazenamento privado um achado que possa orientar investigações futuras. Usar RFC quando uma mudança arquitetural exigir discussão e guardar no Git o ADR da decisão explicitamente aprovada.

## Como verificar

Em um projeto de teste, use um ADR vigente, um ADR substituído e um RFC em discussão sobre o mesmo fluxo. Verifique se a Panan aplica o ADR vigente, identifica uma divergência sustentada pelo código e registra o achado no local privado autorizado. O resultado deve manter as propostas pendentes com seu estado original.
