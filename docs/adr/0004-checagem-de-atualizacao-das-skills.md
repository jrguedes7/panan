# ADR-0004 Checagem de atualização das skills

- **Estado** Aprovado
- **Data da decisão** 2026-12-09
- **Escopo** Panan e Panan Ticket
- **Complementado por** [ADR-0010](0010-avisar-apenas-atualizacoes-com-origem-verificavel.md)

## Contexto

Cada skill pode ser instalada separadamente. Uma mudança no README ou em outra pasta da mesma branch pode alterar o commit remoto sem mudar os arquivos instalados da skill em uso.

## Decisão

Cada chamada tenta comparar os arquivos da skill usada com sua pasta publicada na branch `main` de `jrguedes7/panan`. O ponteiro é o identificador Git da árvore dessa pasta. Quando o instalador informa a árvore de origem, a comparação distingue uma publicação posterior de uma edição local. Uma divergência sem origem registrada é apresentada como tal.

A checagem consulta metadados públicos e mantém a instalação intacta. Se encontrar uma nova versão, orienta o usuário a revisar e atualizar. O trabalho pode seguir quando a consulta remota estiver indisponível.

## Consequências

O aviso reflete a skill em uso, inclusive se apenas um script publicado mudar. A verificação não precisa do npm nem envia arquivos do projeto investigado. As duas pastas incluem o mesmo utilitário para manter a instalação independente. [Guia de instalação](../../INSTALACAO.md#aviso-de-atualização)

Revisite a decisão se o formato do ponteiro do instalador mudar ou as consultas ao GitHub causarem atrasos frequentes.
