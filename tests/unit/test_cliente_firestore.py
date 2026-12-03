"""O cliente real da nuvem (V2 Fase 3), sem rede e sem `google-auth`.

Três coisas são protegidas aqui, e nenhuma é detalhe de biblioteca:

- o documento chega ao Firestore no formato tipado, com `bool` antes de `int`
  e `integerValue` em texto — errar isso grava `cancelado: 1` no lugar de
  `cancelado: true`, e o dashboard do dono mente sem dar erro;
- a URL é a do id derivado, com `PATCH`, que é o que faz reenviar sobrescrever
  em vez de duplicar a venda de sábado;
- **toda** falha sai como `ErroDaNuvem`, com `permanente` separando o que o
  tempo conserta do que só uma pessoa conserta.
"""

from __future__ import annotations

import json

import pytest

from sistema_lanchonete.nuvem.cliente import ErroDaNuvem
from sistema_lanchonete.nuvem.firestore import (
    ClienteFirestore,
    RespostaHTTP,
    campo,
    documento_para_firestore,
)


class TransporteFalso:
    """Guarda o que receberia e devolve a resposta combinada."""

    def __init__(self, status: int = 200, corpo: str = "{}") -> None:
        self.status = status
        self.corpo = corpo
        self.pedidos: list[tuple[str, dict]] = []

    def patch_json(self, url: str, corpo: dict) -> RespostaHTTP:
        self.pedidos.append((url, corpo))
        return RespostaHTTP(self.status, self.corpo)


class TransporteQueExplode:
    def __init__(self, erro: Exception) -> None:
        self._erro = erro

    def patch_json(self, url: str, corpo: dict) -> RespostaHTTP:
        raise self._erro


def cliente(transporte) -> ClienteFirestore:
    return ClienteFirestore("turing-prod", transporte, base="https://exemplo.invalido")


# --- o formato tipado -------------------------------------------------------


def test_booleano_nao_vira_numero():
    """`bool` é subclasse de `int` em Python: testar `int` primeiro gravaria 1."""
    assert campo(True) == {"booleanValue": True}
    assert campo(False) == {"booleanValue": False}


def test_inteiro_vai_como_texto():
    """O `int64` do Firestore não cabe no `number` do JSON."""
    assert campo(17) == {"integerValue": "17"}


def test_ausencia_continua_ausencia():
    """`None` é `nullValue`, e não zero nem string vazia — a gaveta não contada."""
    assert campo(None) == {"nullValue": None}


def test_texto_lista_e_mapa():
    assert campo("38.00") == {"stringValue": "38.00"}
    assert campo([1]) == {"arrayValue": {"values": [{"integerValue": "1"}]}}
    assert campo({"a": "b"}) == {"mapValue": {"fields": {"a": {"stringValue": "b"}}}}


def test_lista_de_itens_aninhada_inteira():
    """O documento da venda tem itens dentro; o aninhamento é o caso normal."""
    convertido = documento_para_firestore(
        {"itens": [{"nome": "X-Salada", "quantidade": 2, "cancelado": False}]}
    )
    dentro = convertido["fields"]["itens"]["arrayValue"]["values"][0]["mapValue"]["fields"]
    assert dentro == {
        "nome": {"stringValue": "X-Salada"},
        "quantidade": {"integerValue": "2"},
        "cancelado": {"booleanValue": False},
    }


def test_tipo_que_o_firestore_nao_recebe_e_permanente():
    """Um `Decimal` que escapasse de `documentos.py` não pode ficar tentando para sempre."""
    from decimal import Decimal

    with pytest.raises(ErroDaNuvem) as erro:
        campo(Decimal("1.00"))
    assert erro.value.permanente is True


# --- a URL e o gesto --------------------------------------------------------


def test_url_leva_projeto_colecao_e_id_derivado():
    transporte = TransporteFalso()
    cliente(transporte).enviar("restaurantes/foodtruck/vendas", "venda-17", {"total": "38.00"})

    url, corpo = transporte.pedidos[0]
    assert url == (
        "https://exemplo.invalido/v1/projects/turing-prod"
        "/databases/(default)/documents/restaurantes/foodtruck/vendas/venda-17"
    )
    assert corpo == {"fields": {"total": {"stringValue": "38.00"}}}


def test_reenviar_bate_na_mesma_url():
    """É o que torna o espelho idempotente: o mesmo id, o mesmo documento."""
    transporte = TransporteFalso()
    alvo = cliente(transporte)
    alvo.enviar("restaurantes/f/vendas", "venda-17", {"total": "38.00"})
    alvo.enviar("restaurantes/f/vendas", "venda-17", {"total": "38.00"})
    assert transporte.pedidos[0][0] == transporte.pedidos[1][0]


def test_resposta_200_nao_levanta():
    transporte = TransporteFalso()

    cliente(transporte).enviar("restaurantes/f/vendas", "venda-1", {"total": "38.00"})

    # Aceitar o 200 não basta: a venda tem que ter saído uma vez, para o documento certo.
    assert len(transporte.pedidos) == 1
    url, corpo = transporte.pedidos[0]
    assert url.endswith("/documents/restaurantes/f/vendas/venda-1")
    assert corpo == {"fields": {"total": {"stringValue": "38.00"}}}


# --- as falhas --------------------------------------------------------------


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_recusa_do_google_e_permanente(status):
    """Credencial, regra do Firestore e projeto errado não melhoram com o tempo."""
    with pytest.raises(ErroDaNuvem) as erro:
        cliente(TransporteFalso(status)).enviar("restaurantes/f/vendas", "venda-1", {})
    assert erro.value.permanente is True


@pytest.mark.parametrize("status", [429, 500, 503])
def test_cota_e_erro_do_google_recuam_e_voltam(status):
    with pytest.raises(ErroDaNuvem) as erro:
        cliente(TransporteFalso(status)).enviar("restaurantes/f/vendas", "venda-1", {})
    assert erro.value.permanente is False


def test_mensagem_do_google_chega_ao_ultimo_erro():
    """Sem ela, a fila guardaria "HTTP 403" e ninguém saberia qual regra barrou."""
    corpo = json.dumps(
        {"error": {"code": 403, "message": "Missing or insufficient permissions.", "status": "X"}}
    )
    with pytest.raises(ErroDaNuvem) as erro:
        cliente(TransporteFalso(403, corpo)).enviar("restaurantes/f/vendas", "venda-1", {})
    assert "Missing or insufficient permissions." in str(erro.value)


def test_corpo_que_nao_e_json_nao_derruba_a_leitura_do_erro():
    """Portal de Wi-Fi devolvendo HTML é o caso real do food truck."""
    with pytest.raises(ErroDaNuvem):
        cliente(TransporteFalso(502, "<html>proxy</html>")).enviar(
            "restaurantes/f/vendas", "venda-1", {}
        )


def test_transporte_quebrado_vira_erro_da_nuvem_temporario():
    """O worker só sabe tratar `ErroDaNuvem`; qualquer outra coisa mataria o ciclo."""
    with pytest.raises(ErroDaNuvem) as erro:
        cliente(TransporteQueExplode(OSError("rede sumiu"))).enviar(
            "restaurantes/f/vendas", "venda-1", {}
        )
    assert erro.value.permanente is False


def test_erro_da_nuvem_do_transporte_passa_inteiro():
    """A classificação de quem autentica não pode ser reescrita aqui."""
    original = ErroDaNuvem("chave revogada", permanente=True)
    with pytest.raises(ErroDaNuvem) as erro:
        cliente(TransporteQueExplode(original)).enviar("restaurantes/f/vendas", "venda-1", {})
    assert erro.value is original
