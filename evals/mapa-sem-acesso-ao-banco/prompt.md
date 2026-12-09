---
tags: [panan]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

preciso entender como as tabelas do módulo de transferências se relacionam, quero um diagrama com a cardinalidade de cada relação pra levar na reunião de arquitetura. não tenho acesso ao banco agora, só ao repositório (migrations/ e transferencias/).

Input files: migrations/001_contas.sql, migrations/002_transferencias.sql, migrations/003_lotes.sql, transferencias/modelos.py, transferencias/extrato.py
