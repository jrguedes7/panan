"""Handler de GET /pedidos?pagina=N&tamanho=M (o roteamento real fica no gateway)."""

import json
import sys

from .db import conectar
from .serializadores import pedido_para_dict
from .servicos import listar_pedidos


def get_pedidos(params):
    pagina = int(params.get("pagina", 1))
    tamanho = min(int(params.get("tamanho", 20)), 500)
    conn = conectar()
    try:
        pedidos = listar_pedidos(conn, pagina, tamanho)
        return {"pagina": pagina, "tamanho": tamanho,
                "pedidos": [pedido_para_dict(p) for p in pedidos]}
    finally:
        conn.close()


if __name__ == "__main__":
    # python -m app.api 1 200
    resposta = get_pedidos({"pagina": sys.argv[1], "tamanho": sys.argv[2]})
    print(json.dumps(resposta, ensure_ascii=False)[:500])
