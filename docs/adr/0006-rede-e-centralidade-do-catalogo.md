# ADR-0006 Navegar pela rede e destacar tabelas centrais

- **Estado** Aprovado
- **Data da decisão** 2026-12-09
- **Escopo** Grafo HTML e identificação de tabelas principais

## Contexto

No layout em colunas, uma tabela com muitas ligações indiretas podia abrir centenas de cartões e sobrepor milhares de linhas. O catálogo também precisava dar um ponto de partida para encontrar as tabelas mais conectadas.

## Decisão

O HTML exibe a vizinhança da tabela selecionada como uma rede navegável. A vista inicial usa a tabela mais conectada e suas vizinhas diretas. Zoom, arraste e profundidade permitem explorar o recorte progressivamente. A seleção preserva o acesso às chaves e à cardinalidade das relações. O arquivo continua autocontido e offline. [Grafo HTML offline](0005-grafo-do-banco-em-html-offline.md)

A Panan destaca candidatas estruturais pelo total de tabelas vizinhas distintas via FK declarada. O desempate usa a quantidade de tabelas que a referenciam e o nome qualificado. FKs paralelas, autorreferências e destinos fora do catálogo ficam fora da contagem adicional. Para afirmar que uma tabela é principal no negócio, a investigação cruza a estrutura com o código, as consultas ou a documentação do fluxo. [Critério de destaque](../../panan/references/catalogo.md#identificar-tabelas-principais)

## Consequências

O mesmo ranking aparece no HTML e na CLI. Um esquema parcial ou sem FKs oferece evidência limitada sobre centralidade. Revisite o critério se os projetos investigados passarem a usar intensivamente relacionamentos mantidos só no código.
