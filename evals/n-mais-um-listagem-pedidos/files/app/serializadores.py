def item_para_dict(item):
    return {"produto": item.produto, "quantidade": item.quantidade, "preco": item.preco}


def pedido_para_dict(pedido):
    itens = [item_para_dict(i) for i in pedido.itens]
    return {
        "id": pedido.id,
        "criado_em": pedido.criado_em,
        "status": pedido.status,
        "cliente": {"id": pedido.cliente.id, "nome": pedido.cliente.nome},
        "itens": itens,
        "total": round(sum(i["quantidade"] * i["preco"] for i in itens), 2),
    }
