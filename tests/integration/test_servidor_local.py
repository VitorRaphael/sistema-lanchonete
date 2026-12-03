"""O servidor de pé numa thread, com porta de verdade — V2 Fase 1.

Diferente de `test_api_local.py`, que exercita as rotas pelo `TestClient` (sem
socket nenhum), aqui o uvicorn sobe mesmo, escuta numa porta do sistema e é
alcançado por HTTP real. É o que prova as três promessas de `api/servidor.py`:
ele sobe, ele desce, e ele **não derruba o PDV** quando não consegue subir.
"""

import socket

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from sistema_lanchonete.api import servidor as servidor_local
from sistema_lanchonete.api.contexto import montar
from sistema_lanchonete.repository.base import Base
from sistema_lanchonete.repository.unit_of_work import UnitOfWork

TEMPO_LIMITE = 5.0


@pytest.fixture
def abrir_contexto():
    """Contexto de teste sobre um banco em memória compartilhado entre threads.

    Mesmo motivo de `test_api_local.py`: o servidor atende noutra thread, e o
    pool padrão do SQLite em memória daria a ela um banco vazio.
    """
    from contextlib import contextmanager

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessao = sessionmaker(bind=engine)()
    uow = UnitOfWork(session=sessao)

    @contextmanager
    def abrir():
        yield montar(uow)

    yield abrir
    sessao.close()


@pytest.fixture
def servidor(abrir_contexto):
    local = servidor_local.subir(abrir_contexto)
    assert local is not None, "o servidor não subiu — veja o sistema_lanchonete.log do teste"
    yield local
    local.encerrar()


def test_servidor_responde_por_http_de_verdade(servidor):
    resposta = httpx.get(f"{servidor.url}/api/v1/saude", timeout=TEMPO_LIMITE)

    assert resposta.status_code == 200
    assert resposta.json()["versao_contrato"] == 1


def test_a_porta_escolhida_esta_na_faixa_do_contrato(servidor):
    assert servidor_local.PORTA_INICIAL <= servidor.porta <= servidor_local.PORTA_FINAL


def test_encerrar_derruba_a_thread(abrir_contexto):
    local = servidor_local.subir(abrir_contexto)

    local.encerrar()

    assert not local.vivo


def test_porta_ocupada_faz_ele_pular_para_a_proxima(abrir_contexto):
    """Porta ocupada não pode significar "hoje o celular não funciona"."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as ocupada:
        ocupada.bind((servidor_local.ENDERECO_DE_ESCUTA, 0))
        ocupada.listen(1)
        porta_ocupada = ocupada.getsockname()[1]

        escolhida = servidor_local.primeira_porta_livre(
            inicio=porta_ocupada, fim=porta_ocupada + 10
        )

        assert escolhida is not None
        assert escolhida > porta_ocupada


def test_faixa_toda_ocupada_devolve_none_e_nao_levanta(abrir_contexto, monkeypatch):
    """A promessa 1: o PDV abre mesmo quando o servidor não tem onde subir.

    `subir()` devolvendo `None` é a resposta inteira — a tela de pareamento lê
    isso como "o servidor não está no ar" e o pai do Vitor segue vendendo.
    """
    monkeypatch.setattr(servidor_local, "primeira_porta_livre", lambda *_, **__: None)

    assert servidor_local.subir(abrir_contexto) is None


def test_ip_da_maquina_nunca_levanta():
    """Sem rede, o QR fica inútil — mas a tela abre e mostra o endereço."""
    ip = servidor_local.ip_da_maquina()

    assert ip.count(".") == 3


class _TomadaSemRota:
    """UDP sem gateway padrão: o `connect` falha, como no Wi-Fi do food truck
    sem internet (roteador sem rota para fora)."""

    def __init__(self, *_args, **_kwargs):
        pass

    def connect(self, _destino):
        raise OSError(101, "Network is unreachable")

    def getsockname(self):
        raise AssertionError("sem rota, não há endereço de origem para ler")

    def close(self):
        pass


class _TomadaComRota(_TomadaSemRota):
    def connect(self, _destino):
        pass

    def getsockname(self):
        return ("192.168.0.50", 54321)


def _placas(*ips):
    """O que `socket.getaddrinfo(socket.gethostname(), None)` devolve: um por IP."""
    return [(socket.AF_INET, socket.SOCK_DGRAM, 17, "", (ip, 0)) for ip in ips]


def _fingir_rede(monkeypatch, tomada, ips_das_placas):
    monkeypatch.setattr(servidor_local.socket, "socket", tomada)
    monkeypatch.setattr(servidor_local.socket, "gethostname", lambda: "caixa-do-food-truck")
    monkeypatch.setattr(
        servidor_local.socket, "getaddrinfo", lambda *_a, **_k: _placas(*ips_das_placas)
    )


@pytest.mark.parametrize(
    ("ips_das_placas", "esperado"),
    [
        (["127.0.1.1", "192.168.0.12"], "192.168.0.12"),
        (["127.0.0.1", "10.0.0.7"], "10.0.0.7"),
        (["172.16.0.9"], "172.16.0.9"),
        (["172.31.255.1"], "172.31.255.1"),
        # 192.168/16 antes de 10/8 antes de 172.16/12 (onde moram Hyper-V, WSL, Docker).
        (["172.17.0.1", "10.0.0.7", "192.168.0.12"], "192.168.0.12"),
        (["172.17.0.1", "10.0.0.7"], "10.0.0.7"),
        # Fora das faixas privadas não serve: loopback, link-local, pública, 172.32.
        (["127.0.1.1", "169.254.3.4", "8.8.4.4", "172.32.0.1"], "127.0.0.1"),
        ([], "127.0.0.1"),
    ],
)
def test_sem_gateway_cai_no_ip_privado_de_uma_placa(monkeypatch, ips_das_placas, esperado):
    """B2.1: sem rota até 8.8.8.8 o QR saía com 127.0.0.1 e nenhum celular
    alcançava o caixa, embora a máquina estivesse na Wi-Fi da loja."""
    _fingir_rede(monkeypatch, _TomadaSemRota, ips_das_placas)

    assert servidor_local.ip_da_maquina() == esperado


def test_sem_gateway_e_sem_resolver_o_nome_devolve_127(monkeypatch):
    _fingir_rede(monkeypatch, _TomadaSemRota, [])

    def nome_que_nao_resolve(*_a, **_k):
        raise socket.gaierror(-2, "Name or service not known")

    monkeypatch.setattr(servidor_local.socket, "getaddrinfo", nome_que_nao_resolve)

    assert servidor_local.ip_da_maquina() == "127.0.0.1"


def test_com_rota_vale_a_placa_da_rota_e_nao_a_lista(monkeypatch):
    """O caminho de sempre continua mandando: a placa que o sistema usaria."""
    _fingir_rede(monkeypatch, _TomadaComRota, ["10.0.0.7"])

    assert servidor_local.ip_da_maquina() == "192.168.0.50"


def test_a_thread_e_daemon(servidor):
    """A promessa 2: fechar a janela não pode deixar o `.exe` no Gerenciador
    de Tarefas esperando uma requisição pendurada."""
    assert servidor._thread.daemon is True
