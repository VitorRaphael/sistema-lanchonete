"""A chave do "Bater pedidos" do app do dono: endereço local + token do dono na nuvem."""

from __future__ import annotations

from datetime import datetime

from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria, ClienteQueRecusa
from sistema_lanchonete.nuvem.rede_local import PublicadorDaRedeLocal
from sistema_lanchonete.services.pareamento_service import Papel, PareamentoService

AGORA = datetime(2026, 11, 25, 18, 30)
COLECAO = "restaurantes/dev/rede"


def _publicador(uow, cliente, url="http://192.168.0.12:8000"):
    endereco = {"url": url}
    return PublicadorDaRedeLocal(uow, cliente, "dev", lambda: endereco["url"]), endereco


def test_publica_endereco_e_token_do_dono(uow):
    cliente = ClienteDeMemoria()
    publicador, _ = _publicador(uow, cliente)

    assert publicador.publicar(AGORA) == 1
    documento = cliente.documentos[(COLECAO, "local")]
    assert documento == {
        "url": "http://192.168.0.12:8000",
        "token": PareamentoService(uow).token_atual(Papel.DONO),
        "atualizado_em": "2026-11-25T18:30:00",
    }


def test_so_sobe_de_novo_quando_o_endereco_ou_o_token_mudam(uow):
    cliente = ClienteDeMemoria()
    publicador, endereco = _publicador(uow, cliente)

    publicador.publicar(AGORA)
    assert publicador.publicar(AGORA) == 0

    endereco["url"] = "http://192.168.0.40:8000"  # o roteador trocou o IP
    assert publicador.publicar(AGORA) == 1

    PareamentoService(uow).gerar(Papel.DONO)  # chave trocada
    assert publicador.publicar(AGORA) == 1
    assert len(cliente.envios) == 3


def test_sem_servidor_local_nao_publica_nada(uow):
    cliente = ClienteDeMemoria()
    publicador, _ = _publicador(uow, cliente, url=None)

    assert publicador.publicar(AGORA) == 0
    assert cliente.envios == []


def test_sem_internet_tenta_de_novo_no_ciclo_seguinte(uow):
    publicador, _ = _publicador(uow, ClienteQueRecusa())
    assert publicador.publicar(AGORA) == 0

    cliente = ClienteDeMemoria()
    publicador._cliente = cliente
    assert publicador.publicar(AGORA) == 1
