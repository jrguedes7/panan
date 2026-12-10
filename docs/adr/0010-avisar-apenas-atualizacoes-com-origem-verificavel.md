# ADR-0010 Avisar apenas sobre atualizações com origem verificável

- **Estado** Aprovado
- **Data da decisão** 2026-12-10
- **Escopo** Apresentação da checagem de atualização na Panan e na Panan Ticket
- **Complementa** [ADR-0004](0004-checagem-de-atualizacao-das-skills.md)

## Contexto

Uma cópia pode divergir da pasta publicada por estar vinculada a outra revisão ou por ter edições locais. Para sugerir atualização, o verificador precisa reconhecer a origem da cópia em uso.

## Decisão

O aviso automático é reservado ao estado `atualizacao_disponivel`. Os estados `diferente` e `alteracao_local` aparecem em uma checagem de versão pedida explicitamente.

O verificador reconhece a origem quando o caminho resolvido da skill está em `~/.agents/skills` e o `.skill-lock.json` identifica a pasta correspondente em `main` de `jrguedes7/panan`. A regra inclui links que resolvem para essa instalação. Cópias físicas em `~/.claude/skills` ou `~/.codex/skills`, cópias locais de projeto fora do diretório global e instalações fixadas em tag ficam sem esse ponteiro.

## Consequências

Uma cópia sem ponteiro recebe `atualizada` se os arquivos coincidirem com os publicados ou `diferente` se divergirem. Para essas instalações, a checagem explícita ajuda a identificar a situação. [Guia de instalação](../../INSTALACAO.md#aviso-de-atualização)

Revisite a decisão se o instalador passar a registrar a origem em outros destinos ou se as cópias manuais ganharem um ponteiro verificável.
