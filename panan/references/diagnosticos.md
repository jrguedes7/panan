# Escolher uma hipótese pela evidência

| Sintoma | Hipóteses que se confundem | Observação que as distingue |
|---|---|---|
| Listagem degrada quando cresce a página | N+1 no ORM, materialização excessiva, serialização cara | Obtenha o número de comandos por requisição, suas formas normalizadas, as linhas retornadas e o tempo após o SQL. Procure o ponto em que acessar uma propriedade dispara outra consulta. |
| Uma única consulta traz poucas entidades e muita informação | Duas coleções carregadas juntas, colunas desnecessárias, agregação depois do JOIN | Compare linhas intermediárias, bytes e chaves finais. Para duas coleções de tamanhos a e b ligadas ao mesmo pai, a junção pode gerar a × b pares para aquele pai. |
| Só certos filtros ou páginas são lentos | Índice incompatível, estimativas ruins, grande deslocamento, sort em disco | Examine o plano do SQL gerado com parâmetros representativos. Compare cardinalidade prevista e observada quando houver medição. Uma varredura pode ser adequada quando grande parte da tabela é necessária. |
| Totais plausíveis, mas divergentes | JOIN incompleto, duas relações 1:N, papéis diferentes, filtro que elimina linha de LEFT JOIN | Declare a granularidade e acompanhe uma chave por etapa. Entregue a correção do cálculo com os filtros, o conjunto de registros e a data de referência atuais. Se outra data também for relevante, como o mês do pagamento, apresente-a separadamente como regra a confirmar. DISTINCT sobre o valor pode apagar ocorrências legítimas. |
| Registros duplicados, misturados ou ausentes | Chave composta parcial, unicidade apenas no ORM, filtro de escopo ou exclusão lógica, política de linha (RLS), partição removida ou separada, NULL em NOT IN | Compare o SQL de cada caminho, a chave completa e o domínio de unicidade. Com RLS, confira também a conta que executa a consulta. Ao avaliar `INNER JOIN`, confira se a FK é aplicável e se o fluxo precisa preservar registros sem correspondência. Use um exemplo com papéis distintos, escopos distintos ou NULL. |
| Páginas repetem itens ou o passado muda | Ordenação com empates, deslocamento após inserções, consulta histórica sobre cadastro atual | Verifique desempate único, momento das leituras, vigência e fuso dos limites do período. Teste linhas na fronteira entre períodos ou páginas. |
| Erro só ocorre sob concorrência | Atualização perdida, disputa por chave única, transação longa, deadlock | Reconstrua leituras, escritas e commits de duas operações sobre a mesma chave. Separe espera por lock, execução de SQL e espera por conexão. |
| Requisição lenta com SQL rápido | Pool esgotado, sessão retida, fila de workers, rede ou montagem dos objetos | Divida o tempo entre aquisição da conexão, execução, transferência e aplicação. Correlacione métricas com a mesma janela de carga. |
| Operação reaparece ou fica pela metade | Retry após commit, efeito externo antes do commit, lote retomado, caminhos em massa sem callbacks | Siga a chave da operação entre tentativas, transação e consumidor. Compare gravações e efeitos derivados pelos caminhos individual e em lote. |
| Leitura imediatamente após escrita está desatualizada | Cache com invalidação incompleta, chave de cache sem escopo, atraso de réplica | Identifique quem atendeu cada leitura e acompanhe uma chave desde o commit. Compare leituras equivalentes nas fontes autorizadas. |
| Erro após mudança de esquema | Preenchimento retroativo ausente, diferença entre valor padrão do ORM e do banco, precisão ou nulabilidade alterada | Cruze o diff do catálogo, o código em execução e registros criados antes e depois da mudança. Veja também clientes que escrevem sem usar o ORM. |

## Big O na aplicação, no SQL e no próprio grafo

| Padrão no código ou no plano | Custo a demonstrar | Verificação |
|---|---|---|
| Busca sequencial em m candidatos para cada uma de n entradas | O(n × m) comparações no pior caso | Confira o tipo real da coleção. Um mapa por chave pode reduzir o custo esperado a O(n + m), com O(m) de memória e tratamento explícito para chaves repetidas. |
| Cópia do acumulador a cada item | O(n²) elementos copiados mesmo com um único laço | Inspecione cópias, concatenações e alocações. Diferencie cópia integral de inserção com custo amortizado. |
| Releitura do histórico a cada novo evento | O(k) para atualizar no evento k e O(n²) ao longo de n eventos | Meça o trabalho acumulado e confira a semântica de uma atualização incremental em retries e eventos fora de ordem. |
| Uma consulta por objeto | 1 + n idas ao banco para uma relação | Separe viagens de rede, trabalho do banco e bytes. Reduzir chamadas por meio de uma junção pode multiplicar linhas. |
| Lote paginado que retém objetos | Memória O(n) mesmo com página de tamanho fixo | Observe o conjunto retido entre páginas e referências na sessão, no serializador e no acumulador. |
| Travessia de dependências com ciclos ou caminhos convergentes | Alcançabilidade em O(V + E) usando adjacência e visitados | Registre nós visitados preservando todas as arestas. Enumerar todos os caminhos é um problema diferente e pode produzir saída exponencial. |

Ao propor uma otimização, confira ordem, multiplicidade, chaves ausentes, comportamento com NULL e pico de memória conforme o caso. Compare o mesmo resultado funcional com entradas representativas. Para SQL, use o plano físico e a distribuição dos dados para fundamentar a estimativa.
