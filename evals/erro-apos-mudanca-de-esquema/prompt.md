---
tags: [panan]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

depois do deploy de ontem a criação de pedido sem cupom começou a falhar com 'NOT NULL constraint failed: pedido.cupom_codigo'. o banco local (dados/loja.db, sqlite) já tá com a migration nova aplicada. a gente já tinha investigado esse banco semana passada com essa mesma skill. o que mudou no esquema desde então e como corrijo?

Input files: app/pedidos.py, migrations/001_inicial.sql, migrations/002_pagamento.sql, migrations/003_cupom.sql, dados/loja.db, .investigar-dados/historico/
