# ADR-0009 Comparar restrições SQLite com nomes gerados

- **Estado** Aprovado
- **Data da decisão** 2026-12-10
- **Escopo** Proteção da linha de base e comparação de CHECKs e FKs no catálogo SQLite
- **Complementa** [ADR-0001](0001-preservar-linha-de-base.md) e [ADR-0007](0007-resumir-definicoes-sql-no-historico.md)

## Contexto

O coletor SQLite gera nomes para CHECKs anônimos e FKs. Uma mudança na definição pode trocar o nome gerado. A contagem por tabela permite aceitar essa mudança, mas uma adição pode compensar o desaparecimento de outra restrição.

## Decisão

A proteção da linha de base verifica reduções na quantidade de CHECKs anônimos e de FKs com nome gerado por tabela. Para FKs, considera as coleções de válidas e inválidas em conjunto. Leituras parciais e perdas de objetos com nome estável continuam sujeitas à proteção do ADR-0001.

Sempre que um identificador gerado da revisão anterior deixar de aparecer e a publicação for permitida, o publicador avisa. O aviso vale com contagem igual ou maior e em redução autorizada. Para detectar desaparecimentos de FKs, compare a união de `foreign_keys` e `invalid_foreign_keys` por tabela. A passagem entre as duas coleções com o mesmo identificador dispensa aviso de desaparecimento.

O aviso informa a tabela, quantos identificadores deixaram de aparecer e uma amostra de até dez identificadores por tipo de restrição. A amostra usa resumos SHA-256 para os CHECKs e os nomes gerados para as FKs. O `changes.json` registra as diferenças completas. Por padrão, novos catálogos protegem também as chaves derivadas das expressões de CHECKs anônimos. A comparação normaliza chaves legadas e usa resumos no relatório e no aviso. A opção `--manter-definicoes` pode guardar texto no novo catálogo. Revisões anteriores permanecem como foram gravadas.

## Consequências

A revisão pode avançar quando a contagem se mantém ou cresce, ou quando houve confirmação para publicar uma redução. Combine o aviso com a migration ou o DDL autorizado para determinar se houve alteração ou remoção. A comparação mede diferenças observáveis no catálogo.

Revisite a decisão se o coletor SQLite passar a obter identificadores estáveis para CHECKs e FKs ou se os avisos dificultarem a leitura em remoções grandes.
