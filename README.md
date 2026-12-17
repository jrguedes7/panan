# Panan

Skill pessoal para investigar lentidão e inconsistências entre aplicação, ORM e banco relacional. Com acesso autorizado, relê o catálogo e compara mudanças no esquema. Para mapear relações, destaca as tabelas principais e permite exportar sob demanda um grafo HTML offline com busca, zoom e arraste. A referência de diagnóstico cobre N+1, multiplicação de linhas, planos, concorrência e complexidade Big O. [Visualizar o grafo](panan/references/grafo.md#visualizar-o-grafo-em-html)

Em cada investigação, a Panan relê as decisões relevantes do projeto e compara a decisão vigente com a evidência. Com autorização para o projeto, registra achados reutilizáveis em um catálogo privado. Uma conclusão pode virar proposta de RFC ou, após aprovação explícita, um ADR versionado. [Fluxo de investigação e decisões](panan/references/decisoes.md)

A skill complementar `$panan-ticket` usa o ticket como a própria demanda. Ela conduz o trabalho em uma branch ou worktree isolada, a partir de um plano aprovado, até a implementação, os testes, a verificação como usuário, a revisão em uma sessão nova e o pull request com escopo explícito. A revisão final e o merge ficam com o engenheiro. Use `$panan` para investigações. [Fluxo do ticket ao PR](panan-ticket/SKILL.md)

## Instalação

Para instalar no Codex dentro de um projeto, rode:

```sh
npx skills@1.10.1 add https://github.com/jrguedes7/panan/tree/main/panan --skill panan -a codex
```

No Codex, chame `$panan` em uma investigação. O guia cobre a instalação de `$panan-ticket`, as versões estáveis por tag, o aviso de atualização e o uso no Claude Code. [Guia de instalação](INSTALACAO.md) · [Releases](https://github.com/jrguedes7/panan/releases)

## Estrutura do projeto

- [panan/](panan/) contém os arquivos instaláveis no formato Agent Skills.
- [panan-ticket/](panan-ticket/) contém a skill para levar uma demanda do ticket ao PR.
- [evals/](evals/) e [tests/](tests/) contêm avaliações, fixtures sintéticos e testes dos utilitários.
- [docs/adr/](docs/adr/) e [docs/rfcs/](docs/rfcs/) contêm as decisões e propostas sobre a própria Panan.
- [SECURITY.md](SECURITY.md) explica como relatar uma vulnerabilidade.

O histórico do catálogo do banco e os registros privados de investigação ficam em armazenamento autorizado fora do controle de versão.

## Validação

O GitHub Actions roda a suíte e verifica os pacotes instaláveis em pull requests e em pushes na `main`. [Workflow de validação](.github/workflows/validar.yml)

Para reproduzir a validação na raiz do projeto, deixe `INVESTIGAR_PSQL` e `INVESTIGAR_PG_URL` vazias. A suíte roda com a biblioteca padrão do Python e pula a integração opcional com PostgreSQL. Para testar o coletor PostgreSQL, aponte `INVESTIGAR_PG_BIN` para a pasta com `initdb`, `pg_ctl` e `psql`. Os testes criam um servidor temporário e o encerram ao final. O PyYAML 6.0.2 é usado apenas pelo validador dos pacotes.

```sh
python -m unittest discover -s tests -v
python -m pip install PyYAML==6.0.2
python tests/validar_pacotes.py
```

## Licença e segurança

O projeto e os pacotes instaláveis usam a licença MIT. Use o canal privado do GitHub para relatar vulnerabilidades. [Licença MIT](LICENSE) · [Política de segurança](SECURITY.md)
