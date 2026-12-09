---
type: llm
focus: trace
weight: 1
---

A correção proposta agrega itens e/ou pagamentos por pedido antes da junção (subconsultas, CTEs ou consultas separadas) ou soma p.total sem as junções que multiplicam linhas, e não depende de DISTINCT sobre valores monetários.
