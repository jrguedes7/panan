# Instalação de panan

A skill segue o formato Agent Skills. A pasta `panan/` contém o `SKILL.md`, as referências, os coletores e os metadados opcionais do Codex. Ela pode ser instalada a partir do Git ou copiada manualmente. [Especificação Agent Skills](https://agentskills.io/specification)

## Instalar a partir do Git com npx

O comando usa o instalador `skills` da Vercel, distribuído pelo npm. Publique o diretório da skill no GitHub. O instalador busca os arquivos diretamente do Git. Para a versão atual do instalador, tenha Node.js 22.20 ou mais recente. [Documentação do instalador](https://github.com/vercel-labs/skills#install-a-skill)

Rode os comandos no projeto em que deseja usar a skill. A URL aponta para a pasta instalável no repositório.

```sh
npx skills add https://github.com/jrguedes7/panan/tree/main/panan --list
npx skills add https://github.com/jrguedes7/panan/tree/main/panan --skill panan -a codex
```

Para Claude Code, use `-a claude-code`. Para disponibilizar a skill em todos os projetos do seu usuário, acrescente `-g` no comando de instalação. Para uma revisão específica, use a URL da tag criada no Git. Repositórios privados usam a autenticação Git já configurada no cliente. [Referência de fontes e opções](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-add)

## Escolher o destino

| Cliente | Instalação pessoal | Instalação por projeto | Como chamar |
|---|---|---|---|
| Codex | `~/.agents/skills/panan` | `<projeto>/.agents/skills/panan` | `$panan` |
| Claude Code | `~/.claude/skills/panan` | `<projeto>/.claude/skills/panan` | `/panan` |

A instalação pessoal fica disponível para os projetos abertos no mesmo cliente local. A instalação por projeto serve para restringir a descoberta àquele projeto. Em outro cliente compatível, use o diretório de skills indicado por ele. [Skills no Codex](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Skills no Claude Code](https://code.claude.com/docs/en/skills#choose-where-skills-load)

Na instalação manual, use a fonte em `panan/`. Os casos de avaliação ficam em `evals/`.

## Instalar no Windows

Abra o PowerShell na raiz deste projeto. O comando instala para o seu usuário do Codex. Para o Claude Code, troque `.agents\skills` por `.claude\skills`. Para usar apenas em um projeto, aponte `$destino` para a pasta correspondente dentro dele.

```powershell
$fonte = (Resolve-Path -LiteralPath '.\panan' -ErrorAction Stop).Path
$destino = Join-Path $env:USERPROFILE '.agents\skills\panan'

if (Test-Path -LiteralPath $destino) {
    throw "A skill já existe em $destino. Siga a seção Atualizar."
}

$arquivos = @(
    'SKILL.md'
    'agents/openai.yaml'
    'references/catalogo.md'
    'references/decisoes.md'
    'references/diagnosticos.md'
    'scripts/mapa.py'
    'scripts/coletar_sqlite.py'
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

1. Localize a instalação anterior. Confira o caminho na lista de skills do cliente quando disponível. Neste ambiente, a primeira versão foi instalada em `~/.codex/skills/investigar-dados`.
2. Mova a pasta da versão anterior para um local de backup **fora das pastas de descoberta**. Assim o cliente encontra uma única cópia da skill. Se a instalação nova falhar, guarde a cópia parcial fora dessas pastas também.
3. Instale a fonte atual em um dos destinos documentados e confirme qual versão o cliente carregou. Para instalações feitas via `npx skills add`, use `npx skills update panan` para buscar revisões da fonte registrada. Para voltar a uma revisão específica, instale a partir da tag correspondente ou restaure o backup ao destino original após retirar a instalação atual das pastas de descoberta. [Comando de atualização](https://github.com/vercel-labs/skills/blob/main/docs/commands.md#skills-update)

O histórico de catálogo e os achados privados ficam no diretório autorizado para cada projeto. Mantenha esses arquivos nos caminhos persistentes já usados pela Panan.

## Verificar a instalação

No Codex, abra uma nova sessão e procure `$panan` no seletor de skills. Se a atualização ainda não aparecer, reinicie o cliente. No Claude Code, digite `/panan`. Para conferir a cópia no Windows, compare os hashes de origem e destino na mesma sessão do PowerShell usada para instalar.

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
