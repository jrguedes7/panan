# ADR-0002 Registrar investigações e consultar decisões

- **Estado** Aprovado
- **Data da decisão** 2026-12-09
- **Escopo** Investigações feitas com a Panan
- **Origem da aprovação** Aprovação do responsável pelo projeto na conversa

## Contexto

O histórico do catálogo mostra mudanças de estrutura ao longo do tempo. A investigação também precisa recuperar a justificativa de decisões anteriores e verificar se elas continuam aplicáveis ao código e à estrutura atuais. As evidências da investigação podem conter informações que exigem armazenamento privado.

## Decisão

A Panan consulta o histórico de decisões do projeto em cada investigação e compara os ADRs vigentes e aplicáveis ao escopo com o que encontra no código, no catálogo e nos dados autorizados. RFCs em discussão ajudam a entender alternativas em análise. Conflitos, premissas que mudaram e lacunas de evidência entram no resultado.

Com autorização para o projeto, a Panan registra automaticamente achados reutilizáveis em armazenamento privado. O caminho sugerido é `.panan/investigacoes/`, fora do controle de versão. Os registros identificam o escopo, as fontes e as decisões relacionadas e guardam apenas a evidência necessária para retomar o caso.

Mudanças arquiteturais que precisam de discussão podem começar em `docs/rfcs/`. Após aprovação explícita da decisão pelo responsável pelo projeto, o ADR correspondente fica em `docs/adr/` ou no local já adotado pelo projeto. Quando uma decisão é substituída, o novo ADR referencia o anterior e registra o motivo da mudança. O registro anterior fica marcado como substituído. [RFC-0001](../rfcs/0001-catalogo-de-investigacoes-e-decisoes.md)

## Consequências

O agente consegue relacionar uma investigação à decisão que orienta a implementação e localizar a origem da conclusão anterior. Projetos que autorizam o registro privado precisam manter esse armazenamento disponível para as próximas investigações. O responsável pelo projeto decide quando uma proposta deve se tornar um ADR vigente.

Revisite esta decisão se o armazenamento em arquivos deixar de permitir que a equipe encontre e verifique as decisões aplicáveis com confiança.
