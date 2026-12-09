"""Relatório mensal de faturamento enviado ao financeiro.

python relatorios/faturamento.py 2026
"""

import sqlite3
import sys
from pathlib import Path

BANCO = Path(__file__).resolve().parent.parent / "dados" / "loja.db"

SQL = """
SELECT strftime('%Y-%m', p.criado_em) AS mes,
       COUNT(DISTINCT p.id)          AS pedidos,
       COUNT(i.id)                   AS itens_vendidos,
       SUM(p.total)                  AS faturamento,
       SUM(pg.valor)                 AS recebido
FROM pedido p
JOIN item_pedido i ON i.pedido_id = p.id
LEFT JOIN pagamento pg ON pg.pedido_id = p.id
WHERE p.status <> 'cancelado'
  AND strftime('%Y', p.criado_em) = ?
GROUP BY mes
ORDER BY mes
"""


def main(ano):
    conn = sqlite3.connect(BANCO)
    print(f"{'mês':<8}{'pedidos':>9}{'itens':>8}{'faturamento':>16}{'recebido':>16}")
    for mes, pedidos, itens, faturamento, recebido in conn.execute(SQL, (ano,)):
        print(f"{mes:<8}{pedidos:>9}{itens:>8}{faturamento or 0:>16.2f}{recebido or 0:>16.2f}")
    conn.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026")
