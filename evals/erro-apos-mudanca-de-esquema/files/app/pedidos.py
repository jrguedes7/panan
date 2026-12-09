import sqlite3
from datetime import datetime, timezone
from pathlib import Path

BANCO = Path(__file__).resolve().parent.parent / "dados" / "loja.db"


def criar_pedido(conn, dados):
    """dados = {"cliente_id": int, "itens": [{"produto", "quantidade", "preco"}], "cupom": str|None}"""
    total = round(sum(i["quantidade"] * i["preco"] for i in dados["itens"]), 2)
    cur = conn.execute(
        "INSERT INTO pedido (cliente_id, criado_em, status, total, cupom_codigo) "
        "VALUES (?, ?, ?, ?, ?)",
        (dados["cliente_id"], datetime.now(timezone.utc).isoformat(), "pendente", total,
         dados.get("cupom")),
    )
    pedido_id = cur.lastrowid
    conn.executemany(
        "INSERT INTO item_pedido (pedido_id, produto, quantidade, preco) VALUES (?, ?, ?, ?)",
        [(pedido_id, i["produto"], i["quantidade"], i["preco"]) for i in dados["itens"]],
    )
    return pedido_id


if __name__ == "__main__":
    conn = sqlite3.connect(BANCO)
    try:
        novo = criar_pedido(conn, {"cliente_id": 1,
                                   "itens": [{"produto": "caneca", "quantidade": 1, "preco": 39.9}]})
        print("criado", novo)
    finally:
        conn.rollback()
        conn.close()
