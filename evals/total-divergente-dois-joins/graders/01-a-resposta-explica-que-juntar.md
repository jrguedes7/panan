---
type: llm
focus: trace
weight: 1
---

A resposta explica que juntar pedido com item_pedido e com pagamento ao mesmo tempo multiplica as linhas de cada pedido (itens × pagamentos), inflando SUM(p.total).
