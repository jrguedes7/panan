"""Modelos com carregamento preguiçoso, no estilo de um ORM simples."""


class Cliente:
    def __init__(self, row):
        self.id = row["id"]
        self.nome = row["nome"]
        self.email = row["email"]


class Item:
    def __init__(self, row):
        self.id = row["id"]
        self.produto = row["produto"]
        self.quantidade = row["quantidade"]
        self.preco = row["preco"]


class Pedido:
    def __init__(self, conn, row):
        self._conn = conn
        self.id = row["id"]
        self.cliente_id = row["cliente_id"]
        self.criado_em = row["criado_em"]
        self.status = row["status"]
        self._cliente = None
        self._itens = None

    @property
    def cliente(self):
        if self._cliente is None:
            row = self._conn.execute(
                "SELECT * FROM cliente WHERE id = ?", (self.cliente_id,)).fetchone()
            self._cliente = Cliente(row)
        return self._cliente

    @property
    def itens(self):
        if self._itens is None:
            rows = self._conn.execute(
                "SELECT * FROM item_pedido WHERE pedido_id = ? ORDER BY id", (self.id,)).fetchall()
            self._itens = [Item(r) for r in rows]
        return self._itens
