"""O layout do cupom do cliente em colunas (`services/recibo_formatter.py`, §9.30).

Puro como o `formatador_cupom`: sem banco, sem relógio, sem impressora. O que
estes testes trancam é o que o papel mostraria errado — linha que passa da
bobina, coluna que desalinha, valor cortado, TOTAL que não cabe na escala.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

import pytest

from sistema_lanchonete.services import recibo_formatter as recibo
from sistema_lanchonete.services.recibo_formatter import DadosDaLoja, ItemDoRecibo

AGORA = datetime(2026, 9, 22, 20, 15)
LARGURAS = (32, 48, 64, 80)

ITENS = [
    ItemDoRecibo(12, "X-Burger Duplo Especial com Bacon e Cheddar", Decimal("32.90"), 2, "sem cebola"),
    ItemDoRecibo(7, "Coca-Cola Lata", Decimal("7.00"), 12),
    ItemDoRecibo(113, "Batata", Decimal("1234.50"), 1),
]


def _textos(documento):
    return [bloco.texto for bloco in documento]


def _largura_no_papel(bloco, escala):
    return len(bloco.texto) * (escala if bloco.ampliado else 1)


# ----------------------------------------------------------------------
# Tabela de itens
# ----------------------------------------------------------------------


@pytest.mark.parametrize("largura", LARGURAS)
def test_nenhuma_linha_da_tabela_passa_da_bobina(largura):
    for linha in _textos(recibo.tabela_de_itens(ITENS, largura)):
        assert len(linha) <= largura, linha


@pytest.mark.parametrize("largura", [44, 47])
def test_a_tabela_larga_tem_as_quatro_colunas_numa_linha(largura):
    linhas = _textos(recibo.tabela_de_itens(ITENS, largura))

    cabecalho = linhas[1]
    assert cabecalho.split() == ["DESCRIÇÃO", "PREÇO", "QTD", "TOTAL"]
    # O TOTAL de cada item termina exatamente na última coluna, como o rótulo.
    coca = next(linha for linha in linhas if linha.startswith("Coca-Cola Lata"))
    assert len(coca) == largura == len(cabecalho)
    assert coca.split()[-3:] == ["7,00", "12", "84,00"]


@pytest.mark.parametrize("largura", [48, 64, 80])
def test_as_colunas_numericas_ficam_alinhadas_entre_os_itens(largura):
    """O fim do PREÇO, da QTD e do TOTAL cai na mesma coluna em todo item."""
    linhas = [
        linha
        for linha in _textos(recibo.tabela_de_itens(ITENS, largura))
        if linha.split()[-1:] and linha.split()[-1][:1].isdigit()
    ]
    fins = {tuple(_fins_dos_numeros(linha)) for linha in linhas}
    assert len(fins) == 1, linhas


def _fins_dos_numeros(linha):
    fins, posicao = [], len(linha)
    for palavra in reversed(linha.split()[-3:]):
        fim = linha.rindex(palavra, 0, posicao) + len(palavra)
        fins.append(fim)
        posicao = linha.rindex(palavra, 0, posicao)
    return fins


def test_valor_grande_alarga_a_coluna_em_vez_de_ser_cortado():
    linhas = _textos(recibo.tabela_de_itens(ITENS, 48))

    assert any(linha.endswith("1.234,50") and "1.234,50" in linha.split()[-3] for linha in linhas)


def test_descricao_comprida_quebra_dentro_da_coluna():
    linhas = _textos(recibo.tabela_de_itens(ITENS, 44))

    inicio = next(i for i, linha in enumerate(linhas) if linha.startswith("X-Burger "))
    continuacao = linhas[inicio + 1]
    # Sem coluna de código, a continuação começa na margem, embaixo da descrição.
    assert continuacao == continuacao.lstrip() and not continuacao[-1:].isdigit()
    assert "Bacon" in " ".join(linhas[inicio : inicio + 3])


def test_na_bobina_estreita_a_tabela_empilha_com_numeros_alinhados():
    """32 colunas com um valor de R$ 1.234,50: a descrição teria menos de 12
    letras numa linha só, então cada item vira duas linhas."""
    linhas = _textos(recibo.tabela_de_itens(ITENS, 32))

    assert linhas[1] == "DESCRIÇÃO"
    assert linhas[2].split() == ["PREÇO", "QTD", "TOTAL"] and len(linhas[2]) == 32
    numeros = [linha for linha in linhas if linha.split()[-1:] and linha.split()[-1][0].isdigit() and linha.startswith(" ")]
    assert ["7,00", "12", "84,00"] in [linha.split() for linha in numeros]
    assert all(len(linha) == 32 for linha in numeros)


@pytest.mark.parametrize("largura", LARGURAS)
def test_a_conta_do_cliente_nao_mostra_observacao(largura):
    """"sem cebola" é recado da cozinha: já saiu no cupom de produção."""
    linhas = _textos(recibo.tabela_de_itens(ITENS, largura))

    assert not any("Obs" in linha or "cebola" in linha for linha in linhas)


def test_a_tabela_fica_entre_tracejados():
    linhas = _textos(recibo.tabela_de_itens(ITENS, 40))

    assert linhas[0] == "-" * 40 and linhas[2] == "-" * 40 and linhas[-1] == "-" * 40


@pytest.mark.parametrize("largura", LARGURAS)
def test_o_cupom_do_cliente_nao_tem_coluna_de_codigo(largura):
    """O id do produto não diz nada ao cliente: a descrição abre a linha."""
    linhas = _textos(recibo.tabela_de_itens(ITENS, largura))

    assert not any("CÓD" in linha for linha in linhas)
    assert linhas[1].startswith("DESCRIÇÃO")
    assert not any(linha.startswith(("12 ", "7 ", "113 ", "000")) for linha in linhas)


# ----------------------------------------------------------------------
# Agrupamento dos itens repetidos
# ----------------------------------------------------------------------


def test_o_mesmo_produto_em_rodadas_diferentes_vira_uma_linha():
    """A foto da Mesa 1: 1 + 2 Artesanal De Picles lançados em duas vezes."""
    itens = [
        ItemDoRecibo(155, "Artesanal De Picles", Decimal("23.00"), 1),
        ItemDoRecibo(295, "Combo", Decimal("62.00"), 1),
        ItemDoRecibo(155, "Artesanal De Picles", Decimal("23.00"), 2),
    ]

    agrupados = recibo.agrupar_itens(itens)

    assert [(i.codigo, i.quantidade, i.total) for i in agrupados] == [
        (155, 3, Decimal("69.00")),
        (295, 1, Decimal("62.00")),
    ]


@pytest.mark.parametrize("largura", LARGURAS)
def test_a_tabela_imprime_o_produto_repetido_uma_vez_so(largura):
    itens = [
        ItemDoRecibo(155, "Artesanal De Picles", Decimal("23.00"), 1),
        ItemDoRecibo(155, "Artesanal De Picles", Decimal("23.00"), 2),
    ]

    linhas = _textos(recibo.tabela_de_itens(itens, largura))

    assert sum("Picles" in linha for linha in linhas) == 1
    assert any(linha.rstrip().endswith("69,00") for linha in linhas)


def test_observacao_diferente_se_junta_na_conta():
    """A observação não sai na conta: separada, viraria linhas idênticas no papel."""
    itens = [
        ItemDoRecibo(12, "X-Burger", Decimal("20.00"), 1, "sem cebola"),
        ItemDoRecibo(12, "X-Burger", Decimal("20.00"), 1, "com cebola"),
        ItemDoRecibo(12, "X-Burger", Decimal("20.00"), 1),
    ]

    agrupados = recibo.agrupar_itens(itens)

    assert [(i.quantidade, i.observacao) for i in agrupados] == [(3, None)]


def test_preco_diferente_nao_se_junta():
    """O cardápio mudou de preço entre as rodadas: duas linhas, cada uma fechando."""
    itens = [
        ItemDoRecibo(12, "X-Burger", Decimal("20.00"), 1),
        ItemDoRecibo(12, "X-Burger", Decimal("22.00"), 1),
    ]

    assert len(recibo.agrupar_itens(itens)) == 2


def test_produtos_diferentes_com_o_mesmo_nome_nao_se_juntam():
    itens = [
        ItemDoRecibo(1, "Suco", Decimal("8.00"), 1),
        ItemDoRecibo(2, "Suco", Decimal("8.00"), 1),
    ]

    assert len(recibo.agrupar_itens(itens)) == 2


# ----------------------------------------------------------------------
# Cabeçalho
# ----------------------------------------------------------------------


def test_o_cabecalho_tem_loja_cidade_comanda_e_data():
    loja = DadosDaLoja("Solvix Lanches", "Campinas", "sp")
    documento = recibo.cabecalho(loja, "RECIBO", 57, AGORA, 40, 2)
    textos = _textos(documento)

    assert documento[0].ampliado and documento[0].negrito and textos[0] == "SOLVIX LANCHES"
    assert not any("Tel" in texto for texto in textos), "o telefone da loja saiu (2026-11-26)"
    assert "Campinas/SP" in textos
    assert "RECIBO" in textos
    comanda = next(texto for texto in textos if texto.startswith("COMANDA Nº 57"))
    assert comanda.endswith("22/09/2026 20:15") and len(comanda) == 40


def test_loja_sem_dados_nao_imprime_linha_vazia_nem_sem_nome():
    """Sem nome cadastrado, quem vai para o destaque é o título do cupom."""
    documento = recibo.cabecalho(DadosDaLoja(), "RECIBO", 1, AGORA, 40, 3)
    textos = _textos(documento)

    assert documento[0].ampliado and textos[0] == "RECIBO"
    assert textos.count("RECIBO") == 1
    assert not any(texto.startswith("Tel") for texto in textos)
    assert "" not in textos


@pytest.mark.parametrize("escala", [2, 3, 4])
@pytest.mark.parametrize("largura", [32, 48])
def test_o_nome_da_loja_ampliado_quebra_na_largura_da_escala(largura, escala):
    loja = DadosDaLoja("Lanchonete do Seu Raphael e Filhos")
    for bloco in recibo.cabecalho(loja, "RECIBO", 1, AGORA, largura, escala):
        assert _largura_no_papel(bloco, escala) <= largura, bloco.texto


@pytest.mark.parametrize(
    ("cidade", "uf", "esperado"),
    [("Campinas", "sp", "Campinas/SP"), ("Campinas", None, "Campinas"), (None, "mg", "MG"), ("  ", "", "")],
)
def test_cidade_e_uf(cidade, uf, esperado):
    assert DadosDaLoja(cidade=cidade, uf=uf).cidade_uf() == esperado


# ----------------------------------------------------------------------
# Total e rodapé
# ----------------------------------------------------------------------


def test_o_total_cabe_numa_linha_ampliada_quando_da():
    documento = recibo.total_em_destaque("TOTAL", Decimal("46"), 40, 2)

    assert len(documento) == 1 and documento[0].ampliado and documento[0].negrito
    assert documento[0].texto.startswith("TOTAL") and documento[0].texto.endswith("R$ 46,00")
    assert len(documento[0].texto) == 20


@pytest.mark.parametrize("escala", [2, 3, 4])
@pytest.mark.parametrize("largura", LARGURAS)
@pytest.mark.parametrize("valor", ["46", "1373.30", "12345.67"])
def test_o_total_nunca_passa_da_bobina_no_papel(largura, escala, valor):
    documento = recibo.total_em_destaque("TOTAL A PAGAR", Decimal(valor), largura, escala)

    for bloco in documento:
        assert _largura_no_papel(bloco, escala) <= largura, (bloco.texto, bloco.ampliado)
    # O valor aparece inteiro, em algum tamanho: cortado, o total mentiria.
    assert any("R$" in bloco.texto for bloco in documento)


def test_o_total_que_nao_cabe_nem_sozinho_sai_no_tamanho_normal():
    """58mm em 4x: 8 caracteres. "R$ 1.373,30" tem 11 — sai em negrito normal."""
    documento = recibo.total_em_destaque("TOTAL", Decimal("1373.30"), 32, 4)

    assert documento[0].texto == "TOTAL" and documento[0].ampliado
    assert documento[-1].texto == "R$ 1.373,30" and not documento[-1].ampliado


def test_o_rodape_tem_operador_local_permanencia_e_aviso():
    textos = _textos(recibo.rodape("Maria", "MESA 12", "1h 05min", 40, "Volte sempre!"))

    assert "OPERADOR(A): Maria" in textos
    # Local e permanência dividem a linha (§9.32): "onde" e "por quanto tempo"
    # são a mesma informação, e juntas economizam uma linha de bobina.
    local_e_tempo = next(t for t in textos if t.startswith("LOCAL: MESA 12"))
    assert local_e_tempo.endswith("Permanência: 1h 05min")
    assert len(local_e_tempo) == 40
    assert "NÃO É DOCUMENTO FISCAL" in textos
    assert textos[-1] == "Volte sempre!"


def test_local_e_permanencia_empilham_quando_nao_cabem_na_mesma_linha():
    """Bobina estreita não pode cortar o local para caber a permanência (§9.32).

    `duas_colunas` nunca corta o valor da direita — numa bobina de 20 colunas a
    linha única estouraria a largura e a IMPRESSORA cortaria, no meio do tempo.
    Empilhado, cada informação sai inteira.
    """
    textos = _textos(recibo.rodape("Maria", "MESA 12", "785h 28min", 20))

    assert "LOCAL: MESA 12" in textos
    assert "Permanência: 785h" in textos and "28min" in textos
    assert all(len(texto) <= 20 for texto in textos)


def test_sem_permanencia_a_linha_nao_sai():
    textos = _textos(recibo.rodape("Maria", "BALCÃO", None, 40))

    assert not any("Permanência" in texto for texto in textos)
    assert "LOCAL: BALCÃO" in textos


@pytest.mark.parametrize(
    ("minutos", "esperado"),
    [(0, "0min"), (45, "45min"), (60, "1h 00min"), (85, "1h 25min"), (61 * 10, "10h 10min")],
)
def test_permanencia(minutos, esperado):
    inicio = datetime(2026, 9, 22, 18, 0)
    fim = datetime.fromtimestamp(inicio.timestamp() + minutos * 60 + 59)

    assert recibo.permanencia(inicio, fim) == esperado


def test_permanencia_sem_inicio_ou_com_relogio_para_tras():
    assert recibo.permanencia(None, AGORA) is None
    assert recibo.permanencia(AGORA, datetime(2026, 9, 22, 20, 0)) is None


def test_o_total_do_item_segue_o_arredondamento_do_sistema():
    """O unitário arredonda ANTES (3,335 → 3,34), como o recibo antigo fazia:
    o total da linha é o que o cliente confere multiplicando o preço impresso."""
    item = ItemDoRecibo(1, "Suco", Decimal("3.335"), 3)

    assert item.total == Decimal("10.02")


# ----------------------------------------------------------------------
# Relatório de 80 colunas (layout fixo)
# ----------------------------------------------------------------------


def test_o_relatorio_de_80_colunas_tem_toda_linha_com_80_caracteres():
    loja = DadosDaLoja("Scooby Lanches - Desk", None, "RJ")
    documento = (
        recibo.cabecalho(loja, "RECIBO", 37457, AGORA, 80, 1, "RELATÓRIO DE CONSUMO")
        + recibo.tabela_de_itens(ITENS, 80)
        + recibo.total_em_destaque("TOTAL", Decimal("23"), 80, 1, ".")
        + recibo.rodape("Valentina", "Mesa 2", "43min", 80)
    )
    for linha in _textos(documento):
        assert len(linha) == 80, linha


def test_as_colunas_fixas_do_relatorio_de_80():
    linhas = _textos(recibo.tabela_de_itens(ITENS, 80))
    cabecalho = linhas[1]
    assert cabecalho.startswith("DESCRIÇÃO") and cabecalho.endswith("QTD         TOTAL")
    longa = linhas[3]
    assert longa[:50] == "X-Burger Duplo Especial com Bacon e Cheddar".ljust(50)
    assert longa[50:60] == "     32,90"
    assert longa[60:66] == "   002"
    assert longa[66:] == "         65,80"
    assert linhas[-2].startswith("Batata") and linhas[-2][60:66] == "   001"


def test_helpers_de_80_colunas():
    assert recibo.pad_end("abc", 5) == "abc  "
    assert recibo.pad_start("abc", 5) == "  abc"
    assert recibo.pad_start("abcdef", 4) == "abcd"
    assert len(recibo.centralizado("TESTE")) == 80
    linha = recibo.linha_pontilhada("TOTAL", "R$ 23,00")
    assert len(linha) == 80 and linha.startswith("TOTAL . .") and linha.endswith("R$ 23,00")


# ----------------------------------------------------------------------
# O relatório centralizado em qualquer bobina a partir de 48 colunas
# ----------------------------------------------------------------------


@pytest.mark.parametrize("largura", [48, 64, 80])
def test_o_relatorio_tem_toda_linha_com_a_largura_da_bobina(largura):
    loja = DadosDaLoja("Scooby Lanches - Desk", "RJ")
    documento = (
        recibo.cabecalho(loja, "RECIBO", 37457, AGORA, largura, 2, subtitulo="RELATÓRIO DE CONSUMO")
        + recibo.tabela_de_itens(ITENS, largura)
        + recibo.total_em_destaque("TOTAL", Decimal("23"), largura, 2, preenchimento=".")
        + recibo.rodape("Valentina", "Mesa 2", "43min", largura)
    )
    textos = _textos(documento)

    assert textos[0] == "=" * largura and textos[-1] == "=" * largura
    assert any(t.strip() == "SCOOBY LANCHES - DESK" for t in textos)
    assert any(t.endswith("PEDIDO: 037457") for t in textos)
    assert any(t.startswith("TOTAL") and t.endswith("R$ 23,00") for t in textos)
    for bloco in documento:
        if bloco.texto and set(bloco.texto) <= set("=-"):
            assert len(bloco.texto) == largura
        assert _largura_no_papel(bloco, 2) <= largura, bloco.texto


@pytest.mark.parametrize("escala", [2, 3, 4])
def test_abaixo_de_80_o_tamanho_da_fonte_amplia_o_nome_e_o_total(escala):
    loja = DadosDaLoja("Scooby", None)
    cab = recibo.cabecalho(loja, "RECIBO", 1, AGORA, 48, escala, subtitulo="X")
    total = recibo.total_em_destaque("TOTAL", Decimal("23"), 48, escala, preenchimento=".")

    assert any(b.ampliado and b.texto == "SCOOBY" for b in cab)
    assert all(b.ampliado for b in total[:1])


def test_em_80_colunas_nada_e_ampliado():
    cab = recibo.cabecalho(DadosDaLoja("Scooby"), "RECIBO", 1, AGORA, 80, 3)
    total = recibo.total_em_destaque("TOTAL", Decimal("23"), 80, 3)

    assert not any(b.ampliado for b in cab + total)


@pytest.mark.parametrize("largura", [48, 64])
def test_no_relatorio_estreito_o_nome_comprido_quebra_em_vez_de_ser_cortado(largura):
    linhas = _textos(recibo.tabela_de_itens(ITENS, largura))

    assert "Bacon" in " ".join(linhas) and "Cheddar" in " ".join(linhas)


# ----------------------------------------------------------------------
# Itens na fonte cheia (2026-11-26)
# ----------------------------------------------------------------------


def test_na_nota_condensada_os_itens_saem_na_fonte_cheia_e_os_tracejados_nao():
    """64 colunas condensadas, itens em 48 na fonte cheia: mesma largura de papel."""
    blocos = recibo.tabela_de_itens(ITENS, 64, 48)

    tracejados = [b for b in blocos if set(b.texto) == {"-"}]
    itens = [b for b in blocos if set(b.texto) != {"-"}]
    assert tracejados and all(b.texto == "-" * 64 and not b.fonte_cheia for b in tracejados)
    assert itens and all(b.fonte_cheia and len(b.texto) <= 48 for b in itens)
    assert itens[0].texto.startswith("DESCRIÇÃO")


def test_sem_largura_de_itens_a_tabela_fica_como_era():
    assert not any(b.fonte_cheia for b in recibo.tabela_de_itens(ITENS, 64))
    assert not any(b.fonte_cheia for b in recibo.tabela_de_itens(ITENS, 48, 48))
