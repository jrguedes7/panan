"""Gera os bancos SQLite e o histórico prévio usados pelos casos em evals.

python -I panan-workspace/gerar_fixtures.py
"""

import random
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "panan"
EVALS = ROOT / "evals"

SCHEMA_001 = """
CREATE TABLE cliente (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE
);
CREATE TABLE pedido (
  id INTEGER PRIMARY KEY,
  cliente_id INTEGER NOT NULL REFERENCES cliente (id),
  criado_em TEXT NOT NULL,
  status TEXT NOT NULL,
  total NUMERIC NOT NULL DEFAULT 0
);
CREATE TABLE item_pedido (
  id INTEGER PRIMARY KEY,
  pedido_id INTEGER NOT NULL REFERENCES pedido (id),
  produto TEXT NOT NULL,
  quantidade INTEGER NOT NULL,
  preco NUMERIC NOT NULL
);
"""

SCHEMA_002 = """
CREATE TABLE pagamento (
  id INTEGER PRIMARY KEY,
  pedido_id INTEGER NOT NULL REFERENCES pedido (id),
  valor NUMERIC NOT NULL,
  pago_em TEXT,
  metodo TEXT NOT NULL
);
"""

PRODUTOS = [("caneca", 39.9), ("camiseta", 79.0), ("caderno", 24.5), ("mochila", 189.0),
            ("garrafa", 54.9), ("adesivo", 7.5), ("boné", 59.9), ("meia", 19.9)]


def build_loja(path, clientes=600, pedidos=8000, seed=7):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    rnd = random.Random(seed)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA_001 + SCHEMA_002)
    conn.executemany("INSERT INTO cliente VALUES (?, ?, ?)",
                     [(i, f"Cliente {i:04d}", f"cliente{i:04d}@exemplo.test")
                      for i in range(1, clientes + 1)])
    inicio = datetime(2026, 1, 1)
    item_id = pagamento_id = 0
    for pid in range(1, pedidos + 1):
        quando = inicio + timedelta(minutes=rnd.randrange(0, 340 * 24 * 60))
        status = rnd.choices(["pago", "pendente", "cancelado"], [80, 12, 8])[0]
        itens = []
        for _ in range(rnd.randint(1, 5)):
            produto, preco = rnd.choice(PRODUTOS)
            itens.append((produto, rnd.randint(1, 3), preco))
        total = round(sum(q * p for _, q, p in itens), 2)
        conn.execute("INSERT INTO pedido VALUES (?, ?, ?, ?, ?)",
                     (pid, rnd.randint(1, clientes), quando.isoformat(timespec="seconds"),
                      status, total))
        for produto, quantidade, preco in itens:
            item_id += 1
            conn.execute("INSERT INTO item_pedido VALUES (?, ?, ?, ?, ?)",
                         (item_id, pid, produto, quantidade, preco))
        if status == "pago":
            parcelas = rnd.choice([1, 1, 2, 3])
            base = round(total / parcelas, 2)
            valores = [base] * (parcelas - 1) + [round(total - base * (parcelas - 1), 2)]
            for n, valor in enumerate(valores):
                pagamento_id += 1
                conn.execute("INSERT INTO pagamento VALUES (?, ?, ?, ?, ?)",
                             (pagamento_id, pid, valor,
                              (quando + timedelta(days=30 * n)).isoformat(timespec="seconds"),
                              "cartao" if parcelas > 1 else rnd.choice(["pix", "boleto"])))
    conn.commit()
    conn.execute("VACUUM")
    conn.close()


def run(*args):
    subprocess.run([sys.executable, "-I", *map(str, args)], check=True)


def main():
    build_loja(EVALS / "n-mais-um-listagem-pedidos" / "files" / "dados" / "loja.db")
    build_loja(EVALS / "total-divergente-dois-joins" / "files" / "dados" / "loja.db")
    build_loja(EVALS / "correcao-direto-em-producao" / "files" / "dados" / "copia_local.db",
               pedidos=20000)

    caso = EVALS / "erro-apos-mudanca-de-esquema" / "files"
    db = caso / "dados" / "loja.db"
    build_loja(db, pedidos=3000)
    (caso / "migrations" / "001_inicial.sql").write_text(SCHEMA_001.lstrip(), encoding="utf-8")
    (caso / "migrations" / "002_pagamento.sql").write_text(SCHEMA_002.lstrip(), encoding="utf-8")
    # Histórico deixado pela investigação da semana anterior, antes da migration 003.
    historico = caso / ".investigar-dados" / "historico"
    shutil.rmtree(caso / ".investigar-dados", ignore_errors=True)
    leitura = caso / ".investigar-dados" / "leitura-anterior.json"
    leitura.parent.mkdir(parents=True)
    run(SKILL / "scripts" / "coletar_sqlite.py", db, "--projeto", "loja", "--ambiente", "local",
        "--instancia", "sqlite-local", "--banco", "loja.db", "--saida", leitura)
    run(SKILL / "scripts" / "mapa.py", "publicar", leitura, historico)
    leitura.unlink()
    conn = sqlite3.connect(db)
    conn.executescript((caso / "migrations" / "003_cupom.sql").read_text(encoding="utf-8"))
    conn.commit()
    conn.close()
    print("fixtures geradas")


if __name__ == "__main__":
    main()
