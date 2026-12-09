"""Consultas usadas pela tela "Pedidos do cliente" (suporte e app)."""


def buscar_pedidos_por_cliente(conn, cliente_id, limite=50):
    return conn.execute(
        """
        SELECT p.id, p.criado_em, p.status, p.total
        FROM pedido p
        WHERE p.cliente_id = ?
        ORDER BY p.criado_em DESC
        LIMIT ?
        """,
        (cliente_id, limite),
    ).fetchall()
