---
tags: [panan]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

a tela de pedidos (GET /pedidos, handler em app/api.py) fica cada vez mais lenta quando aumento o tamanho da página. com tamanho=20 vai bem mas com 200 já demora bem mais e o pessoal do suporte usa 500. o banco é o sqlite em dados/loja.db. investiga o porquê e me diz o que mudar, sem mexer no banco

Input files: app/api.py, app/db.py, app/modelos.py, app/servicos.py, app/serializadores.py, app/__init__.py, dados/loja.db
