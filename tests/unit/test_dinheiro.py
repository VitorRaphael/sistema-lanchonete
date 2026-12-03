"""`dinheiro()`: a única porta de entrada de valor monetário (A3-05)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sistema_lanchonete.services.dinheiro import dinheiro


@pytest.mark.parametrize("booleano", [True, False])
def test_dinheiro_recusa_bool(booleano):
    """`bool` é subclasse de `int`: sem recusa, `dinheiro(True)` virava R$ 1,00."""
    with pytest.raises(TypeError):
        dinheiro(booleano)


def test_float_continua_recusado():
    with pytest.raises(TypeError):
        dinheiro(0.1)


@pytest.mark.parametrize("tipo_invalido", [None, [1], (1,), b"1", {"valor": 1}])
def test_tipo_que_nao_e_dinheiro_e_recusado(tipo_invalido):
    with pytest.raises(TypeError, match="não é aceito"):
        dinheiro(tipo_invalido)


@pytest.mark.parametrize("texto", ["abc", "", "1,50", "12.3.4"])
def test_texto_que_nao_e_numero_levanta_valor_invalido(texto):
    with pytest.raises(ValueError, match="inválido"):
        dinheiro(texto)


@pytest.mark.parametrize("nao_finito", ["NaN", "Infinity", "-Infinity", Decimal("NaN"), Decimal("Infinity")])
def test_nao_finito_e_recusado(nao_finito):
    with pytest.raises(ValueError, match="inválido"):
        dinheiro(nao_finito)


@pytest.mark.parametrize("valor", [Decimal("100000000.00"), "-100000000", 10**9, Decimal("1E+30")])
def test_acima_do_teto_das_colunas_e_recusado(valor):
    with pytest.raises(ValueError, match="fora da faixa"):
        dinheiro(valor)


def test_o_teto_exato_ainda_passa():
    assert dinheiro("99999999.99") == Decimal("99999999.99")
    assert dinheiro("-99999999.99") == Decimal("-99999999.99")


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("2.345", "2.35"),  # meio centavo sobe (ROUND_HALF_EVEN daria 2.34)
        ("2.344", "2.34"),
        ("-2.345", "-2.35"),  # ROUND_HALF_UP afasta do zero
        (5, "5.00"),
        ("7", "7.00"),
        (Decimal("0.005"), "0.01"),
    ],
)
def test_arredonda_para_duas_casas_com_meio_centavo_para_cima(entrada, esperado):
    resultado = dinheiro(entrada)

    assert resultado == Decimal(esperado)
    assert resultado.as_tuple().exponent == -2
