# Grafo, ranking e recortes

Use o catálogo JSON ou uma revisão salva. Em um diagnóstico, mostre um recorte se ele ajudar a explicar o fluxo. O HTML já calcula o destaque estrutural. Rode `principais` quando precisar do ranking como lista.

```sh
python panan/scripts/mapa.py recorte "<revisao-ou-catalogo.json>" --tabela public.foto --profundidade 1
```

O recorte Mermaid destaca as tabelas selecionadas. Repita `--tabela` para incluir outros focos.

## Ler a cardinalidade no grafo

A seta aponta do filho para o pai. `pais por filho` e `filhos por pai` explicitam a direção de cada limite. A PK aparece no nó e cada FK composta apresenta os pares de colunas na ordem declarada.

| Notação | Leitura |
|---|---|
| `1` | Exatamente um. Para pais por filho, requer FK ativa e validada, origem obrigatória e alvo único. |
| `0..1` | Até um. Na direção filho para pai, o zero contempla tanto uma FK opcional quanto uma FK cuja garantia de existência está por verificar. O rótulo da relação indica o motivo quando a garantia estiver por verificar. |
| `0..N` ou `1..N` | Vários são possíveis. Alguns esquemas MySQL permitem referenciar no pai uma chave sem unicidade. O MySQL 8.4 recusa novas FKs assim por padrão, mas esquemas criados antes podem mantê-las. No SQLite, uma FK assim está quebrada. No PostgreSQL 18, uma FK temporal pode corresponder a várias linhas do pai. |
| `0..?`, `1..?` ou `?..1` | O `?` indica o limite sem evidência suficiente. Por exemplo, um alvo fora da coleta tem unicidade por verificar. |

Uma aresta tracejada com o rótulo `FK com problema` ou `FK inválida` indica uma FK declarada que o SQLite rejeita nas escritas quando as FKs estão ativas. O rótulo traz o motivo.

A unicidade efetiva das colunas de origem limita a um filho por pai. Uma chave única contida nas colunas de origem já basta. Outros checks, triggers e regras da aplicação podem impor limites adicionais. Numa tabela associativa, mantenha o nó e ambas as FKs. Verifique a unicidade do par antes de afirmar que o mesmo vínculo só pode ocorrer uma vez.

O grafo descreve o que a estrutura do catálogo permite afirmar. Para vínculos do ORM e hipóteses por convenção, acrescente arestas tracejadas na apresentação do caso, rotuladas com a origem e a confiança. Para amostras, informe a chave sem valores pessoais, o tamanho e o alcance observado. Mantenha essas evidências fora das FKs declaradas no snapshot.

Um objeto que deixou de aparecer é uma diferença de visibilidade até confirmar escopo e permissões. Uma remoção junto de uma adição também pode ser uma renomeação. Para afirmar o motivo, confronte com uma migration, DDL ou histórico autorizado.

## Identificar tabelas principais

O comando `principais` ordena candidatas por número de tabelas vizinhas distintas ligadas por FK no catálogo. Em caso de empate, vem primeiro a tabela referenciada por mais vizinhas distintas. Persistindo o empate, vale a ordem do nome qualificado. Autorreferências e tabelas fora do catálogo ficam fora da contagem. Várias FKs entre as mesmas duas tabelas contam como uma vizinha no total. A mesma vizinha pode aparecer nas duas direções se houver referência mútua.

Da raiz do projeto Panan, use o caminho da revisão ou de um catálogo JSON.

```sh
python panan/scripts/mapa.py principais ".panan/historico/ESCOPO/000000000002" --limite 5
```

O JSON traz `complete` para indicar a cobertura e, em `tables`, o nome qualificado (`name`), o total de vizinhas (`degree`), quantas referenciam a tabela (`incoming`) e quantas ela referencia (`outgoing`). O total é a união das duas direções.

Apresente os números, as direções dos vínculos e o escopo da leitura. O ranking mede centralidade no esquema visível. Ao investigar um fluxo, confronte as candidatas com as tabelas usadas no código, consultas relevantes ou documentação para justificar a importância de negócio. Sem essa evidência, mantenha o destaque estrutural e indique a cobertura disponível.

## Visualizar o grafo em HTML

Use o comando `html` com a pasta de uma revisão ou um catálogo JSON e um caminho novo em um diretório privado. Abra o arquivo gerado diretamente no navegador. O HTML inclui os controles e os dados necessários para navegar offline.

Da raiz do projeto Panan, substitua `ESCOPO` pelo diretório do seu catálogo e escolha um arquivo de saída ainda inexistente. Use um destino privado, fora do controle de versão.

```sh
python panan/scripts/mapa.py html ".panan/historico/ESCOPO/000000000002" --saida ".panan/grafo-revisao-2.html"
```

O `catalog.json` da revisão escolhida alimenta o estado atual do grafo. O `changes.json` da mesma revisão indica a base anterior e fornece os valores antes e depois de cada mudança exibida. Sem o relatório de alterações, o HTML abre o grafo da leitura escolhida sem comparação entre revisões.

- O HTML abre na primeira tabela do ranking quando houver candidatas. O foco fica no centro e a rede começa com as vizinhas diretas.
- Busque pelo nome da tabela ou da coluna. A busca prioriza o nome exato da tabela. Selecione uma tabela na lista ou clique em um nó para mudar o foco.
- Arraste a área da rede para mover a visualização e use o zoom para explorar os vínculos. Amplie o recorte em **Profundidade**, de zero a três saltos a partir da tabela selecionada.
- As setas saem da tabela filha e apontam para a tabela referenciada. Consulte a chave primária da tabela em foco e os pares de colunas e cardinalidades no painel **Vínculos do recorte**.
- Com `changes.json` ao lado do `catalog.json` da revisão, filtre a lista por tabelas modificadas ou adicionadas. O painel **Alterações da revisão** também mostra tabelas, colunas e FKs que deixaram de aparecer. Tipos, nulabilidade e detalhes de FKs podem ser comparados lado a lado com os valores anteriores.

Um catálogo parcial pode ser navegado, com indicação de que a comparação exige uma leitura completa. O HTML leva nomes, chaves e outras informações estruturais do banco, incluindo as diferenças exibidas. Guarde-o junto dos artefatos privados da investigação. Definições SQL brutas, valores padrão e registros do banco ficam fora do arquivo. Uma política de conteúdo no próprio HTML bloqueia conexões de rede e só executa o programa do modelo, identificado pelo hash calculado na exportação.
