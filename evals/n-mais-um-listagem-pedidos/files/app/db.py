import sqlite3
from pathlib import Path

BANCO = Path(__file__).resolve().parent.parent / "dados" / "loja.db"


def conectar():
    conn = sqlite3.connect(BANCO)
    conn.row_factory = sqlite3.Row
    return conn
