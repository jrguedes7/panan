from .modelos import Conta


def cabecalho_extrato(session, conta_id):
    conta = session.get(Conta, conta_id)
    return {
        "titular": conta.titular.nome,
        "agencia": conta.agencia.nome if conta.agencia else None,
        "conta": conta.numero,
    }
