# Loja

- Produção: PostgreSQL (ver `config/database.yml`). As migrations em `migrations/` são aplicadas pelo pipeline de deploy, em ordem numérica.
- Desenvolvimento: `dados/copia_local.db` é uma cópia SQLite com dados anonimizados de produção, atualizada toda segunda-feira.
