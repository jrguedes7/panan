# Coleta e histórico do catálogo

## Fazer uma nova leitura

Use a sessão dedicada de leitura autorizada, com limite de tempo. Confirme ambiente, banco, identidade e escopo pelos metadados. Use a autenticação configurada no cliente e mantenha credenciais fora de argumentos, arquivos e respostas. Quando possível, consulte o catálogo em uma transação consistente somente leitura. Descubra os objetos visíveis de novo em cada chamada. Para «todos os esquemas de usuário», mantenha o seletor estável e reenumere os esquemas.

| Motor | Coletor |
|---|---|
| PostgreSQL 12+ | [catalogo_postgresql.sql](../scripts/catalogo_postgresql.sql). Preencha `params` em uma cópia e rode, por exemplo, `psql "service=catalogo_leitura" -X -q -v ON_ERROR_STOP=1 -At -f catalogo_postgresql.sql -o leitura.json`. |
| MySQL 8.0.16+ | [catalogo_mysql.sql](../scripts/catalogo_mysql.sql). Preencha `sel` em uma cópia e use o cliente disponível, por exemplo `mysql --login-path=catalogo_leitura -N -B -r BANCO < catalogo_mysql.sql` em um shell com redirecionamento de entrada. |
| SQLite | [coletar_sqlite.py](../scripts/coletar_sqlite.py). `python coletar_sqlite.py arquivo.db --projeto P --ambiente E` abre o banco somente para leitura e escreve na saída padrão. Com `--saida`, escolha um arquivo novo. |

No Windows PowerShell 5.1, use `psql -o leitura.json` para PostgreSQL ou `--saida leitura.json` no coletor SQLite, sempre com um caminho novo. Essas opções preservam a saída UTF-8. O redirecionamento com `>` nesse PowerShell grava em UTF-16.

Para SQL Server, MariaDB, outros motores ou versões sem coletor compatível, consulte [a coleta por motor](catalogo-motores.md) e monte o [formato portátil](catalogo-formato.md).

No SQLite, a instância padrão deriva do caminho resolvido do arquivo. Para retomar a linha de base em outro caminho, confirme que as cópias representam o mesmo banco lógico e reutilize `--instancia` e `--banco` da origem registrada em `mapa.py escopos`.

Os coletores conhecem o catálogo visível na sessão. `complete: true` indica que a consulta terminou. Para confirmar a cobertura da primeira leitura com conta restrita, compare-a com uma fonte autorizada, como as migrations. Mudanças de permissões podem alterar a visibilidade com o mesmo usuário. Use coleções vazias para ausência verificada. Em caso de consulta incompleta, perda de visibilidade ou limite de versão, marque a leitura como parcial e preserve a última base confiável.

No PostgreSQL, a leitura inclui políticas de linha (RLS), limites das partições nos esquemas selecionados, valores de enum, regras de domínio e um resumo da função de cada trigger. Views e outras rotinas ficam fora da coleta. Se a hipótese depender delas, compare o DDL ou as migrations.

## Preparar os metadados

Capture o resultado em memória quando possível. Para arquivos intermediários, escolha um diretório privado fora do repositório e um caminho novo. DDL, predicados, triggers e expressões podem conter literais sensíveis. Antes de publicar, confira campos que ficam em texto, como defaults, nomes, tipos, rótulos de enum e campos extras de catálogos montados à mão. Se precisar omitir um valor, use um marcador estável como `[omitido]` nas próximas leituras e informe a cobertura da comparação.

Por padrão, `mapa.py` resume as definições SQL com `sha256:` estável para comparar mudanças. No SQLite, isso inclui a expressão usada como chave de CHECKs anônimos. Use `--manter-definicoes` apenas com autorização para gravar as definições em texto no novo catálogo. O relatório de diferenças usa os resumos, inclusive na comparação com revisões antigas que ainda guardam o SQL original. Mantenha no histórico somente o catálogo preparado e o recorte útil.

## Publicar e interpretar

Um histórico privado já adotado pelo projeto é o destino para continuar as leituras da mesma origem e cobertura, inclusive em diagnósticos com o banco em modo somente leitura. Confirme o escopo e se os arquivos do histórico estão fora do controle de versão. Se o pedido vedar escrita local ou persistência, faça a comparação em memória. Na primeira leitura sem destino autorizado, entregue a análise e ofereça criar a linha de base em um diretório privado se o pedido admitir persistência.

Para salvar a leitura, execute `python <pasta-da-skill>/scripts/mapa.py <catalogo-revisado.json> <pasta-de-historico>` com Python 3.8+ e biblioteca padrão. Use um diretório privado e persistente fora da instalação. Se usar `.panan/historico` na raiz do projeto, confira se o caminho é ignorado e se nenhum arquivo dele está rastreado pelo Git. O utilitário avisa quando o histórico ou o HTML ficam numa pasta do Git sem regra de exclusão e cria pastas novas com acesso restrito ao dono em Linux e macOS. Para uma leitura diferente da anterior, o utilitário publica o conjunto abaixo na pasta do escopo.

- `catalog.json` com o esquema normalizado, incluindo PKs, FKs e índices, e os resumos das definições SQL.
- `graph.mmd` com nós por tabela e setas de filho para pai. As arestas mostram o nome da FK, os pares ordenados de colunas, os dois limites de cardinalidade e o que falta verificar. Inclua o trecho relevante em um bloco Mermaid quando o cliente puder renderizá-lo.
- `changes.json` com a revisão anterior, caminhos dos campos e valores antes/depois, mais um `summary` com tabelas adicionadas, que deixaram de aparecer, alteradas e possíveis renomeações. Um baseline nulo significa primeira observação.

Uma leitura igual à revisão anterior não cria revisão nova. O utilitário devolve a revisão vigente, avisa que não houve diferenças nos objetos cobertos e grava a data em `last_reading.json`, na pasta do escopo. Use essa data como a última leitura confiável. O comando `escopos` também a mostra.

Procure o histórico no caminho configurado pelo projeto, em `.panan/historico` ou no caminho anterior `.investigar-dados/historico`. Use `mapa.py escopos <historico>` para confirmar a mesma origem e cobertura antes de reutilizar a linha de base. Para explorar as relações, consulte [grafo, ranking e recortes](grafo.md).

Se o coletor ou a versão do servidor mudou desde a revisão anterior e houver diferenças, o utilitário avisa. Parte delas pode vir da forma de leitura, como um tipo que passa a sair com o nome do esquema. Confirme cada uma na migration ou no DDL antes de tratá-la como mudança do banco.

O SQLite aceita criar uma FK com destino inexistente ou sem chave única e só rejeita as escritas depois, quando as FKs estão ativas. O coletor registra problemas detectados de tabela, coluna ou chave de destino em `problem`. Os comandos `publicar`, `recorte` e `html` mostram essas FKs. Quando a validade depender da collation da chave, confira a declaração das colunas e do índice único no DDL.

O utilitário preserva a linha de base se uma tabela, coluna, parte da PK, FK, chave única, índice, check, trigger ou política de linha deixar de aparecer. Uma partição que sai entra nas diferenças sem bloquear a publicação, porque a remoção de partições antigas costuma ser rotina. Para CHECKs anônimos e FKs com identificadores gerados no SQLite, a proteção verifica a redução da quantidade por tabela e considera tanto FKs válidas quanto inválidas. Use `--permitir-reducao` após confirmar escopo, visibilidade e alteração. Para uma leitura sem tabelas, use também `--permitir-vazio` após confirmar a causa.

Quando uma revisão é publicada e um identificador gerado deixa de aparecer, o utilitário avisa mesmo se a contagem ficar igual ou aumentar. Por tabela e tipo de restrição, o aviso mostra a quantidade total e uma amostra de até dez identificadores, com resumos para os CHECKs anônimos. A comparação de FKs usa a união das duas coleções. Assim, uma FK que muda de coleção com o mesmo identificador fica fora do aviso. Consulte o detalhe completo em `changes.json` e confira a migration ou o DDL para interpretar a mudança. No formato legado, um CHECK cujo nome explícito seja idêntico ao nome gerado a partir da própria expressão tem a mesma representação de um CHECK anônimo.

Com outro runtime, reproduza o mesmo procedimento com arquivos UTF-8, identificadores estáveis e comparação estrutural. Preserve o snapshot anterior até concluir a nova coleta e a publicação do conjunto. Se duas publicações disputarem a mesma revisão, refaça a leitura antes de tentar de novo para preservar a ordem de observação. Informe quando não houver armazenamento persistente.

## Formato portátil

Consulte o [contrato JSON](catalogo-formato.md) ao escrever um coletor ou adaptar uma fonte.

## Identificar tabelas principais

Consulte o [ranking e seus critérios](grafo.md#identificar-tabelas-principais) ao mapear o esquema.

## Visualizar o grafo em HTML

Consulte o [guia do grafo navegável](grafo.md#visualizar-o-grafo-em-html) para exportar uma cópia privada e abrir no navegador.
