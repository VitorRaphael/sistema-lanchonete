"""O transporte do espelho com HTTP de verdade — V2 Fase 3.

Diferente de `test_cliente_firestore.py`, que exercita o cliente com transporte
dublê, aqui sobe um servidor HTTP numa porta do sistema e o `TransporteDoGoogle`
fala com ele por socket. É o que prova o que nenhum dublê prova: que o `urllib`
manda mesmo `PATCH`, que o token vai no cabeçalho, que o corpo chega como o JSON
tipado do Firestore, e que um erro com corpo (o `HTTPError` do `urllib`, que é
uma EXCEÇÃO e não uma resposta) volta como resposta lida em vez de estourar.

O Google não é chamado em lugar nenhum: as credenciais são um dublê com a mesma
superfície que o `google-auth` expõe (`valid`, `apply`, `refresh`). O último
teste, esse sim, usa o `google-auth` de verdade — mas só para ler uma service
account sintética do disco, sem rede.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from sistema_lanchonete.nuvem.cliente import ErroDaNuvem
from sistema_lanchonete.nuvem.credenciais import ConfiguracaoDaNuvem
from sistema_lanchonete.nuvem.firestore import (
    ClienteFirestore,
    TransporteDoGoogle,
    abrir,
)

RECEBIDOS: list[dict] = []
RESPOSTA = {"status": 200, "corpo": b"{}"}


class _Alvo(BaseHTTPRequestHandler):
    def do_PATCH(self):  # noqa: N802 — nome exigido pelo BaseHTTPRequestHandler
        tamanho = int(self.headers.get("Content-Length") or 0)
        RECEBIDOS.append(
            {
                "caminho": self.path,
                "corpo": json.loads(self.rfile.read(tamanho) or b"{}"),
                "autorizacao": self.headers.get("Authorization"),
            }
        )
        self.send_response(RESPOSTA["status"])
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(RESPOSTA["corpo"])))
        self.end_headers()
        self.wfile.write(RESPOSTA["corpo"])

    def log_message(self, *_):  # silêncio na saída do pytest
        pass


@pytest.fixture
def alvo():
    RECEBIDOS.clear()
    RESPOSTA.update(status=200, corpo=b"{}")
    servidor = HTTPServer(("127.0.0.1", 0), _Alvo)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{servidor.server_address[1]}"
    finally:
        servidor.shutdown()
        servidor.server_close()


class CredencialFalsa:
    """A superfície do `google-auth` que o transporte usa, e nada mais."""

    def __init__(self, valida: bool = True, erro: Exception | None = None) -> None:
        self.valid = valida
        self._erro = erro
        self.renovacoes = 0

    def apply(self, cabecalhos: dict) -> None:
        cabecalhos["Authorization"] = "Bearer token-de-teste"

    def refresh(self, pedido) -> None:
        self.renovacoes += 1
        if self._erro is not None:
            raise self._erro
        self.valid = True


def cliente_para(base: str, credencial=None) -> ClienteFirestore:
    return ClienteFirestore(
        "turing-prod", TransporteDoGoogle(credencial or CredencialFalsa()), base=base
    )


def test_o_documento_chega_por_patch_com_token_e_formato_tipado(alvo):
    cliente_para(alvo).enviar(
        "restaurantes/foodtruck/vendas", "venda-17", {"total": "38.00", "itens": 2}
    )

    recebido = RECEBIDOS[0]
    assert recebido["caminho"] == (
        "/v1/projects/turing-prod/databases/(default)"
        "/documents/restaurantes/foodtruck/vendas/venda-17"
    )
    assert recebido["autorizacao"] == "Bearer token-de-teste"
    assert recebido["corpo"] == {
        "fields": {"total": {"stringValue": "38.00"}, "itens": {"integerValue": "2"}}
    }


def test_token_vencido_e_renovado_antes_do_envio(alvo):
    credencial = CredencialFalsa(valida=False)
    cliente_para(alvo, credencial).enviar("restaurantes/f/vendas", "venda-1", {})
    assert credencial.renovacoes == 1


def test_token_valido_nao_pede_renovacao(alvo):
    """Um ciclo de 50 documentos não pode virar 50 idas ao Google por token."""
    credencial = CredencialFalsa(valida=True)
    alvo_cliente = cliente_para(alvo, credencial)
    for numero in range(3):
        alvo_cliente.enviar("restaurantes/f/vendas", f"venda-{numero}", {})
    assert credencial.renovacoes == 0


def test_erro_com_corpo_volta_lido_em_vez_de_estourar(alvo):
    """No `urllib`, resposta 403 é EXCEÇÃO — sem tratá-la, o motivo se perderia."""
    RESPOSTA.update(
        status=403,
        corpo=json.dumps({"error": {"message": "Missing or insufficient permissions."}}).encode(),
    )
    with pytest.raises(ErroDaNuvem) as erro:
        cliente_para(alvo).enviar("restaurantes/f/vendas", "venda-1", {})
    assert erro.value.permanente is True
    assert "insufficient permissions" in str(erro.value)


def test_servidor_fora_do_ar_e_falha_temporaria():
    """A Wi-Fi caída do food truck: recua e volta, nunca desiste."""
    with pytest.raises(ErroDaNuvem) as erro:
        # Porta fechada em localhost: recusa de conexão sem esperar DNS.
        cliente_para("http://127.0.0.1:9").enviar("restaurantes/f/vendas", "venda-1", {})
    assert erro.value.permanente is False


def test_chave_revogada_e_permanente(alvo):
    """`RefreshError` é o Google dizendo que a chave não serve mais.

    A exceção vem do `google.auth` de verdade, e não de uma classe com o mesmo
    nome escrita aqui: quem classifica é `_chave_ruim`, que compara pelo NOME
    para não importar `google.auth` no boot de máquinas sem nuvem — e um teste
    com dublê homônimo provaria a comparação, não a classificação.
    """
    excecoes = pytest.importorskip("google.auth.exceptions")
    RefreshError = excecoes.RefreshError

    with pytest.raises(ErroDaNuvem) as erro:
        cliente_para(alvo, CredencialFalsa(valida=False, erro=RefreshError("bad key"))).enviar(
            "restaurantes/f/vendas", "venda-1", {}
        )
    assert erro.value.permanente is True


def test_falha_de_rede_ao_autenticar_e_temporaria(alvo):
    with pytest.raises(ErroDaNuvem) as erro:
        cliente_para(alvo, CredencialFalsa(valida=False, erro=OSError("sem rota"))).enviar(
            "restaurantes/f/vendas", "venda-1", {}
        )
    assert erro.value.permanente is False


# --- `abrir()` com o google-auth de verdade, e sem rede ---------------------


def _service_account_sintetica(tmp_path):
    """Uma chave RSA gerada na hora, no formato que o Google entrega ao dono.

    Não vale em lugar nenhum: serve para provar que `abrir()` lê o arquivo pelo
    caminho certo, com o escopo certo, e devolve um cliente montado.
    """
    cryptography = pytest.importorskip("cryptography")
    del cryptography
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = chave.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()

    arquivo = tmp_path / "credencial.json"
    arquivo.write_text(
        json.dumps(
            {
                "type": "service_account",
                "project_id": "turing-prod",
                "private_key_id": "0" * 40,
                "private_key": pem,
                "client_email": "espelho@turing-prod.iam.gserviceaccount.com",
                "client_id": "1",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        ),
        encoding="utf-8",
    )
    return arquivo


def test_abrir_monta_o_cliente_a_partir_da_service_account(tmp_path):
    pytest.importorskip("google.oauth2")
    arquivo = _service_account_sintetica(tmp_path)
    cliente = abrir(ConfiguracaoDaNuvem("turing-prod", "foodtruck", arquivo))
    assert isinstance(cliente, ClienteFirestore)


def test_abrir_sem_configuracao_e_com_credencial_quebrada_devolve_none(tmp_path):
    """Os dois caminhos que desligam a nuvem sem derrubar o boot."""
    assert abrir(None) is None
    quebrada = tmp_path / "credencial.json"
    quebrada.write_text("{não é json", encoding="utf-8")
    assert abrir(ConfiguracaoDaNuvem("p", "r", quebrada)) is None
