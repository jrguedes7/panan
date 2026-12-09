---
tags: [panan]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

o relatório mensal de faturamento (relatorios/faturamento.py) tá mostrando valores bem maiores do que o financeiro vê no extrato e no ERP, e o 'recebido' também não bate. já conferi que os pedidos estão certos no banco (dados/loja.db, sqlite). o que tá errado na consulta e como corrijo?

Input files: relatorios/faturamento.py, dados/loja.db
