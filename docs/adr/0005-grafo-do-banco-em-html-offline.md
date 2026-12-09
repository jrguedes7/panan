# ADR-0005 Exportar o grafo do banco em HTML offline

- **Estado** Aprovado
- **Data da decisão** 2026-12-09
- **Escopo** Visualização de catálogos e revisões da Panan

## Contexto

O Mermaid permite visualizar e compartilhar recortes pequenos. Em esquemas maiores, localizar uma coluna, explorar os vizinhos de uma tabela e acompanhar mudanças entre revisões exige navegação. Os nomes e vínculos do catálogo podem ser sensíveis.

## Decisão

A Panan oferece um comando explícito para exportar um HTML autocontido a partir de um catálogo ou de uma revisão já salva. A página contém a busca, o grafo e os dados estruturais necessários à navegação. A comparação usa o relatório da revisão quando disponível e mostra valores anteriores e atuais de tipo, nulabilidade e chaves estrangeiras. Definições SQL brutas, valores padrão e registros do banco ficam fora do HTML. [Guia do grafo](../../panan/references/catalogo.md#visualizar-o-grafo-em-html)

O usuário guarda o HTML junto aos artefatos privados da investigação. O exportador exige um nome de arquivo novo e usa a mesma interpretação de chaves e cardinalidades da saída Mermaid.

## Consequências

A visualização funciona em um navegador sem conexão. A publicação do catálogo continua independente da geração do HTML. O arquivo exportado contém estrutura do banco e deve receber o mesmo tratamento de acesso que o catálogo.

Revisite a decisão se os catálogos reais deixarem de ser navegáveis com o recorte atual ou se o formato de revisão mudar.
