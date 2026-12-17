# Instalação das skills Panan

A skill segue o formato Agent Skills. A pasta `panan/` contém o `SKILL.md`, as referências, os coletores e os metadados opcionais do Codex. Ela pode ser instalada a partir do Git ou copiada manualmente. [Especificação Agent Skills](https://agentskills.io/specification)

## Instalar a partir do Git com npx

O comando usa o instalador `skills` da Vercel, distribuído pelo npm. Publique o diretório da skill no GitHub. O instalador busca os arquivos diretamente do Git. Para a versão atual do instalador, tenha Node.js 22.20 ou mais recente. Os comandos fixam a versão do instalador para que o npx não execute automaticamente uma publicação nova dele. Para trocar de versão, revise as notas do instalador e altere o número nos comandos. [Documentação do instalador](https://github.com/vercel-labs/skills#install-a-skill)

Rode os comandos no projeto em que deseja usar a skill. A URL aponta para a pasta instalável no repositório.

```sh
npx skills@1.10.1 add https://github.com/jrguedes7/panan/tree/main/panan --list
npx skills@1.10.1 add https://github.com/jrguedes7/panan/tree/main/panan --skill panan -a codex
```

Para Claude Code, use `-a claude-code`. Para disponibilizar a skill em todos os projetos do seu usuário, acrescente `-g` no comando de instalação. Para uma revisão específica, use a URL da tag criada no Git. Repositórios privados usam a autenticação Git já configurada no cliente. [Referência de fontes e opções](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-add)

### Instalar uma versão estável

Use a tag de uma versão publicada para reproduzir a instalação. Os comandos abaixo instalam a `v0.2.0` após ela aparecer em Releases. [Versões da Panan](https://github.com/jrguedes7/panan/releases)

```sh
npx skills@1.10.1 add https://github.com/jrguedes7/panan/tree/v0.2.0/panan --skill panan -a codex
npx skills@1.10.1 add https://github.com/jrguedes7/panan/tree/v0.2.0/panan-ticket --skill panan-ticket -a codex
```

Para Claude Code, troque `-a codex` por `-a claude-code`. Use `-g` para instalação global. Para atualizar uma instalação fixada na `v0.1.0`, repita o comando com a tag nova e o mesmo cliente e escopo da instalação anterior. O comando `update` usa a referência que ficou registrada na instalação.

## Instalar a Panan Ticket

Use a Panan Ticket quando o ticket for a própria demanda e o trabalho precisar chegar a um PR com os resultados dos testes e de uma revisão em sessão nova. O engenheiro decide sobre o plano, faz a revisão final e realiza o merge. Use a Panan para investigações. [Fluxo do ticket ao PR](panan-ticket/SKILL.md)

Os comandos abaixo exigem que a revisão com `panan-ticket/` esteja publicada em `main`. Execute o primeiro na raiz do projeto em que deseja usar a skill ou use o segundo para disponibilizá-la em todos os seus projetos. Para Claude Code, use `-a claude-code` em qualquer um deles.

```sh
npx skills@1.10.1 add https://github.com/jrguedes7/panan/tree/main/panan-ticket --skill panan-ticket -a codex
npx skills@1.10.1 add https://github.com/jrguedes7/panan/tree/main/panan-ticket --skill panan-ticket -a codex -g
```

Para instalar a partir de uma cópia local, copie a pasta `panan-ticket/` inteira para o diretório de skills do cliente na tabela abaixo. Preserve a estrutura, com `SKILL.md` diretamente em `panan-ticket/`. Depois, invoque `$panan-ticket` no Codex ou `/panan-ticket` no Claude Code e informe o ticket.

## Escolher o destino

| Cliente | Instalação pessoal | Instalação por projeto | Como chamar |
|---|---|---|---|
| Codex | `~/.agents/skills/panan` | `<projeto>/.agents/skills/panan` | `$panan` |
| Codex | `~/.agents/skills/panan-ticket` | `<projeto>/.agents/skills/panan-ticket` | `$panan-ticket` |
| Claude Code | `~/.claude/skills/panan` | `<projeto>/.claude/skills/panan` | `/panan` |
| Claude Code | `~/.claude/skills/panan-ticket` | `<projeto>/.claude/skills/panan-ticket` | `/panan-ticket` |

A instalação pessoal fica disponível para os projetos abertos no mesmo cliente local. A instalação por projeto serve para restringir a descoberta àquele projeto. Em outro cliente compatível, use o diretório de skills indicado por ele. [Skills no Codex](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Skills no Claude Code](https://code.claude.com/docs/en/skills#choose-where-skills-load)

Na instalação manual da skill de investigação, use a fonte em `panan/`. Os casos de avaliação ficam em `evals/`.

## Instalar a Panan de investigação no Windows

Abra o PowerShell na raiz deste projeto. O comando instala para o seu usuário do Codex. Para o Claude Code, troque `.agents\skills` por `.claude\skills`. Para usar apenas em um projeto, aponte `$destino` para a pasta correspondente dentro dele.

```powershell
$fonte = (Resolve-Path -LiteralPath '.\panan' -ErrorAction Stop).Path
$destino = Join-Path $env:USERPROFILE '.agents\skills\panan'

if (Test-Path -LiteralPath $destino) {
    throw "A skill já existe em $destino. Siga a seção Atualizar."
}

$arquivos = @(
    'SKILL.md'
    'LICENSE'
    'agents/openai.yaml'
    'assets/grafo.html'
    'references/catalogo.md'
    'references/catalogo-formato.md'
    'references/catalogo-motores.md'
    'references/decisoes.md'
    'references/diagnosticos.md'
    'references/grafo.md'
    'scripts/mapa.py'
    'scripts/coletar_sqlite.py'
    'scripts/verificar_atualizacao.py'
    'scripts/catalogo_postgresql.sql'
    'scripts/catalogo_mysql.sql'
)
foreach ($arquivo in $arquivos) {
    if (-not (Test-Path -LiteralPath (Join-Path $fonte $arquivo) -PathType Leaf)) {
        throw "Arquivo ausente na fonte: $arquivo"
    }
}
foreach ($arquivo in $arquivos) {
    $alvo = Join-Path $destino $arquivo
    [IO.Directory]::CreateDirectory((Split-Path -Parent $alvo)) | Out-Null
    [IO.File]::Copy((Join-Path $fonte $arquivo), $alvo)
}
Get-Item -LiteralPath (Join-Path $destino 'SKILL.md')
```

No macOS ou Linux, crie a pasta no destino da tabela e copie os mesmos arquivos da lista, mantendo os caminhos relativos. Ao final, `SKILL.md` deve estar diretamente dentro de `panan`. Testes, bancos sintéticos e configurações locais de permissões ficam na pasta de desenvolvimento.

## Atualizar ou voltar à versão anterior

1. Localize a instalação anterior. Confira o caminho na lista de skills do cliente quando disponível. Versões anteriores à Panan usavam o nome `investigar-dados`, por exemplo `~/.codex/skills/investigar-dados`.
2. Mova a pasta da versão anterior para um local de backup **fora das pastas de descoberta**. Assim o cliente encontra uma única cópia da skill. Se a instalação nova falhar, guarde a cópia parcial fora dessas pastas também.
3. Instale a fonte atual em um dos destinos documentados e confirme qual versão o cliente carregou. Para instalações feitas via `npx skills@1.10.1 add`, use `npx skills@1.10.1 update panan` para buscar revisões da fonte registrada. Para voltar a uma revisão específica, instale a partir da tag correspondente ou restaure o backup ao destino original após retirar a instalação atual das pastas de descoberta. [Comando de atualização](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-update)

O histórico de catálogo e os achados ficam em diretórios privados. Para continuar a leitura do mesmo escopo, a Panan reutiliza o histórico já adotado pelo projeto, salvo restrição de escrita local. Na primeira leitura, ela oferece criar a linha de base se ainda faltar autorização para o destino. O registro de achados segue a autorização de armazenamento dada pelo projeto.

### Aviso de atualização

A Panan e a Panan Ticket tentam comparar a skill em uso com a pasta correspondente na branch `main` de `jrguedes7/panan` a cada chamada. O verificador usa Python 3.8+ e consulta apenas metadados públicos da publicação no GitHub. Essa checagem é independente do acesso ao banco e respeita restrições de rede ou do GitHub. A skill sugere atualizar quando o verificador identifica uma atualização disponível. Em uma checagem pedida diretamente, ela também informa divergências sem origem identificada, alterações locais e falhas da consulta. [API de árvores do GitHub](https://docs.github.com/en/rest/git/trees#get-a-tree)

O aviso automático exige que o caminho real da skill, após resolver links, esteja em `~/.agents/skills/` e que o `~/.agents/.skill-lock.json` registre a origem `jrguedes7/panan`, a branch `main` e a árvore da pasta correspondente. Isso inclui o Claude Code quando usa um link para essa instalação global. Cópias físicas em `~/.claude/skills/` ou `~/.codex/skills/`, cópias locais de projeto fora do diretório global e instalações fixadas em tag ficam sem ponteiro de origem reconhecido. Se os arquivos coincidirem, a checagem informa `atualizada`. Se divergirem, ela informa `diferente` numa checagem pedida diretamente.

A árvore pública fica em cache por até um dia, em `%LOCALAPPDATA%\panan` no Windows ou em `~/.cache/panan` nos demais sistemas. Ao detectar uma divergência ainda sem confirmação, o verificador reconsulta o GitHub. A confirmação fica em um arquivo por skill e pode ser reutilizada offline enquanto a árvore em cache for válida e a árvore correspondente, os arquivos locais e o ponteiro de origem permanecerem iguais. Uma publicação pode levar até um dia para ser percebida. Em uma instalação fixada em tag, compare releases no GitHub para escolher a próxima versão. Para desativar a checagem, defina a variável abaixo.

```sh
export PANAN_VERIFICAR_ATUALIZACAO=0
```

Ao receber o aviso, revise a publicação e, se quiser alinhar a instalação global, rode apenas o comando da skill que deseja atualizar. Para uma instalação por projeto, use `-p` no lugar de `-g`. [Comando de atualização](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-update)

```sh
npx skills@1.10.1 update panan -g
npx skills@1.10.1 update panan-ticket -g
```

## Verificar a instalação

No Codex, procure `$panan` no seletor de skills, inclusive em uma conversa existente. Se a atualização ainda não aparecer, reinicie o cliente e reabra a conversa. No Claude Code, digite `/panan`. Para conferir a cópia no Windows, compare os hashes de origem e destino na mesma sessão do PowerShell usada para instalar. [Documentação de skills do Codex](https://learn.chatgpt.com/docs/build-skills#create-a-skill)

```powershell
foreach ($arquivo in $arquivos) {
    $original = (Get-FileHash -LiteralPath (Join-Path $fonte $arquivo)).Hash
    $instalado = (Get-FileHash -LiteralPath (Join-Path $destino $arquivo)).Hash
    if ($original -ne $instalado) { throw "Cópia divergente: $arquivo" }
}
```

Os scripts de coleta SQLite e publicação do grafo usam Python 3.8 ou superior com a biblioteca padrão. Nos outros motores, a leitura usa o cliente ou conector já disponível para o banco autorizado. A skill pode investigar código e migrations quando o banco estiver inacessível. [Procedimento de catálogo](panan/references/catalogo.md)

Para uma primeira verificação, abra um projeto de teste que tenha migrations SQL e use este pedido no Codex. No Claude Code, inicie com `/panan`.

> Use $panan para montar um mapa provisório das tabelas a partir das migrations deste projeto. Limite a investigação aos arquivos locais. Mostre as chaves, as FKs compostas na ordem declarada e as cardinalidades que o DDL permite afirmar.

Para autorizar o registro automático, especifique o escopo e o destino no pedido, como neste exemplo.

> Neste projeto, autorizo a Panan a salvar achados reutilizáveis e sanitizados em .panan/investigacoes/, em chamadas futuras também. Mantenha as decisões arquiteturais sujeitas à minha aprovação antes de registrá-las como aceitas.

Para testar a coleta real pela primeira vez, use uma cópia local descartável e uma saída nova dentro de um diretório privado. O coletor SQLite recusa arquivos de saída existentes. Revise o catálogo antes de guardar ou compartilhar arquivos, pois DDL, defaults e triggers podem conter valores sensíveis.
