"""O leitor de pedidos do Firestore: consulta, decodificação e resposta com máscara.

Transporte de mentira: o que se prende é o formato do que vai e do que volta, e
que o PDV só ESCREVE os campos da resposta (a máscara) — escrever o documento
inteiro apagaria o que o dono mandou.
"""

import json
from urllib.parse import parse_qs, urlparse

import pytest

from sistema_lanchonete.nuvem.cliente import ErroDaNuvem
from sistema_lanchonete.nuvem.firestore import (
    ClienteFirestore,
    RespostaHTTP,
    campo,
    documento_do_firestore,
    valor_de_campo,
)

COLECAO = "restaurantes/loja/pedidos"


class Transporte:
    def __init__(self, resposta: RespostaHTTP):
        self.resposta = resposta
        self.chamadas: list[tuple[str, str, dict]] = []

    def post_json(self, url, corpo):
        self.chamadas.append(("POST", url, corpo))
        return self.resposta

    def patch_json(self, url, corpo):
        self.chamadas.append(("PATCH", url, corpo))
        return self.resposta


def _cliente(status=200, corpo="[]"):
    transporte = Transporte(RespostaHTTP(status, corpo))
    return ClienteFirestore("projeto", transporte), transporte


def _documento(pid, **campos_):
    return {
        "document": {
            "name": f"projects/projeto/databases/(default)/documents/{COLECAO}/{pid}",
            "fields": {c: campo(v) for c, v in campos_.items()},
        },
        "readTime": "2026-10-31T14:00:00Z",
    }


# -- decodificação ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "valor",
    ["38.00", "", 7, 0, -3, True, False, None, ["a", 1, {"b": None}], {"x": {"y": [1, 2]}}, 1.5],
)
def test_campo_e_valor_de_campo_sao_inversos(valor):
    decodificado = valor_de_campo(campo(valor))
    assert decodificado == valor
    assert type(decodificado) is type(valor)  # bool não vira int, int não vira str


def test_tipo_desconhecido_vira_none_e_nao_um_valor_inventado():
    assert valor_de_campo({"geoPointValue": {"latitude": 1}}) is None
    assert valor_de_campo({}) is None


def test_documento_do_firestore_decodifica_os_campos():
    doc = {"fields": {"valor": {"stringValue": "10.00"}, "funcionario_id": {"integerValue": "7"}}}
    assert documento_do_firestore(doc) == {"valor": "10.00", "funcionario_id": 7}
    assert documento_do_firestore({}) == {}


# -- listar_pendentes ---------------------------------------------------------------------------


def test_a_consulta_pede_so_os_pendentes_da_colecao_certa():
    cliente, transporte = _cliente()
    cliente.listar_pendentes(COLECAO, limite=7)

    metodo, url, corpo = transporte.chamadas[0]
    assert metodo == "POST"
    assert url.endswith("/v1/projects/projeto/databases/(default)/documents/restaurantes/loja:runQuery")
    consulta = corpo["structuredQuery"]
    assert consulta["from"] == [{"collectionId": "pedidos"}]
    assert consulta["limit"] == 7
    assert consulta["where"]["fieldFilter"] == {
        "field": {"fieldPath": "status"},
        "op": "EQUAL",
        "value": {"stringValue": "PENDENTE"},
    }


def test_devolve_o_id_do_documento_e_os_campos_decodificados():
    corpo = json.dumps([
        _documento("abc", tipo="QUITACAO_CONSUMO", funcionario_id=7, modo="PARCIAL", valor="12.50", status="PENDENTE"),
        _documento("def", tipo="QUITACAO_CONSUMO", funcionario_id=8, modo="TOTAL", valor=None, status="PENDENTE"),
    ])
    cliente, _ = _cliente(corpo=corpo)
    pedidos = cliente.listar_pendentes(COLECAO)

    assert [p.id for p in pedidos] == ["abc", "def"]
    assert pedidos[0].dados == {
        "tipo": "QUITACAO_CONSUMO", "funcionario_id": 7, "modo": "PARCIAL", "valor": "12.50", "status": "PENDENTE",
    }
    assert pedidos[0].dados["funcionario_id"] == 7 and isinstance(pedidos[0].dados["funcionario_id"], int)
    assert pedidos[1].dados["valor"] is None


def test_resposta_de_nenhum_resultado_traz_so_o_readTime():
    cliente, _ = _cliente(corpo=json.dumps([{"readTime": "2026-10-31T14:00:00Z"}]))
    assert cliente.listar_pendentes(COLECAO) == []


def test_resposta_que_nao_e_json_ou_nao_e_lista():
    with pytest.raises(ErroDaNuvem, match="não é JSON"):
        _cliente(corpo="<html>portal do Wi-Fi</html>")[0].listar_pendentes(COLECAO)
    assert _cliente(corpo='{"inesperado": true}')[0].listar_pendentes(COLECAO) == []


def test_erros_da_consulta_sao_permanentes_ou_temporarios_como_no_envio():
    corpo = json.dumps({"error": {"message": "The query requires an index."}})
    with pytest.raises(ErroDaNuvem, match="requires an index") as permanente:
        _cliente(400, corpo)[0].listar_pendentes(COLECAO)
    assert permanente.value.permanente is True
    with pytest.raises(ErroDaNuvem) as temporario:
        _cliente(503, "{}")[0].listar_pendentes(COLECAO)
    assert temporario.value.permanente is False


def test_transporte_que_levanta_vira_erro_da_nuvem():
    class Quebrado:
        def post_json(self, url, corpo):
            raise OSError("rede caiu")

    with pytest.raises(ErroDaNuvem, match="Falha de transporte"):
        ClienteFirestore("projeto", Quebrado()).listar_pendentes(COLECAO)


# -- responder -------------------------------------------------------------------------------------


def test_a_resposta_so_escreve_os_campos_dela_pela_mascara():
    cliente, transporte = _cliente()
    cliente.responder(COLECAO, "abc", {"status": "APLICADO", "motivo": None, "saldo_depois": "0.00"})

    metodo, url, corpo = transporte.chamadas[0]
    assert metodo == "PATCH"
    assert urlparse(url).path.endswith("/documents/restaurantes/loja/pedidos/abc")
    mascara = parse_qs(urlparse(url).query)["updateMask.fieldPaths"]
    assert mascara == ["status", "motivo", "saldo_depois"]  # e nada mais: o resto do pedido fica
    assert corpo == {"fields": {
        "status": {"stringValue": "APLICADO"},
        "motivo": {"nullValue": None},
        "saldo_depois": {"stringValue": "0.00"},
    }}


def test_resposta_para_pedido_apagado_e_permanente_e_rede_caida_nao():
    with pytest.raises(ErroDaNuvem) as apagado:
        _cliente(404, "{}")[0].responder(COLECAO, "x", {"status": "APLICADO"})
    assert apagado.value.permanente is True
    with pytest.raises(ErroDaNuvem) as fora:
        _cliente(503, "{}")[0].responder(COLECAO, "x", {"status": "APLICADO"})
    assert fora.value.permanente is False
