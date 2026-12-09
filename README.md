# Panan

Skill pessoal para investigar lentidão e inconsistências entre aplicação, ORM e banco relacional. Ela cruza evidências de código e catálogo, gera um grafo de chaves e relações e compara leituras do esquema. A referência de diagnóstico cobre N+1, multiplicação de linhas, planos, concorrência e complexidade Big O.

Em cada investigação, a Panan relê as decisões relevantes do projeto e compara a decisão vigente com a evidência. Com autorização para o projeto, registra achados reutilizáveis em um catálogo privado. Uma conclusão pode virar proposta de RFC ou, após aprovação explícita, um ADR versionado. [Fluxo de investigação e decisões](panan/references/decisoes.md)

O nome é inspirado em uma personagem de Cyberpunk 2077.

## Instalação

Para instalar no Codex dentro de um projeto, rode:

```sh
npx skills add https://github.com/jrguedes7/panan/tree/main/panan --skill panan -a codex
```

No Codex, chame `$panan` em uma investigação. O guia cobre instalação manual, atualização e Claude Code. [Guia de instalação](INSTALACAO.md)

## Estrutura do projeto

- [panan/](panan/) contém os arquivos instaláveis no formato Agent Skills.
- [evals/](evals/) e [tests/](tests/) contêm avaliações, fixtures sintéticos e testes dos utilitários.
- [docs/adr/](docs/adr/) e [docs/rfcs/](docs/rfcs/) contêm as decisões e propostas sobre a própria Panan.

O histórico do catálogo do banco e os registros privados de investigação ficam em armazenamento autorizado fora do controle de versão.
