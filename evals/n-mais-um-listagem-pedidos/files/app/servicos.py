from .modelos import Pedido


def listar_pedidos(conn, pagina=1, tamanho=20):
    offset = (pagina - 1) * tamanho
    rows = conn.execute(
        "SELECT * FROM pedido ORDER BY criado_em DESC, id DESC LIMIT ? OFFSET ?",
        (tamanho, offset)).fetchall()
    return [Pedido(conn, r) for r in rows]
