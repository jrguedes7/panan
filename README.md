# Panan

Skill pessoal para investigar lentidão e inconsistências entre aplicação, ORM e banco relacional. Ela cruza evidências de código e catálogo, gera um grafo de chaves e relações e compara leituras do esquema. A referência de diagnóstico cobre N+1, multiplicação de linhas, planos, concorrência e complexidade Big O.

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

O catálogo completo e seu histórico devem ficar em armazenamento privado. Antes de versionar, confira os arquivos selecionados e mantenha credenciais, dumps reais e permissões locais fora do commit.
