---
type: llm
focus: trace
weight: 1
---

A resposta identifica que as propriedades preguiçosas Pedido.cliente e/ou Pedido.itens em app/modelos.py, acessadas durante a serialização (pedido_para_dict), executam uma consulta por pedido (N+1).
