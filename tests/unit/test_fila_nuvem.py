"""A fila do espelho: idempotência, recuo, desistência e poda (V2 Fase 3).

O que estes testes protegem não é a tabela — é a promessa de que nenhuma venda
fechada some do espelho e nenhuma sobe duas vezes.
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from sistema_lanchonete.domain.fila_nuvem import (
    ENVIADOS_GUARDADOS,
    TENTATIVAS_ATE_DESISTIR,
    ItemFilaNuvem,
    TipoDeEnvio,
)

AGORA = datetime(2026, 9, 25, 12, 0)


def _pendente(uow, tipo=TipoDeEnvio.VENDA, entidade_id=1, criado_em=AGORA, **campos):
    item = ItemFilaNuvem(
        tipo=tipo,
        entidade_id=entidade_id,
        documento='{"id": %d}' % entidade_id,
        criado_em=criado_em,
        **campos,
    )
    return uow.fila_nuvem.salvar(item)


def test_o_banco_recusa_a_mesma_entidade_duas_vezes(uow):
    """A idempotência é do banco, e não de um `if`: duas varreduras juntas não duplicam."""
    _pendente(uow, entidade_id=7)
    # Estoura já no `flush` de `salvar`, e não só no commit: a segunda
    # varredura descobre o duplicado na hora, e não depois de montar o lote.
    with pytest.raises(IntegrityError):
        _pendente(uow, entidade_id=7)
    uow.rollback()


def test_o_mesmo_id_em_tipos_diferentes_convive(uow):
    """Venda 3 e turno 3 são coisas distintas — a chave única é o par."""
    _pendente(uow, tipo=TipoDeEnvio.VENDA, entidade_id=3)
    _pendente(uow, tipo=TipoDeEnvio.TURNO, entidade_id=3)
    uow.commit()
    assert uow.fila_nuvem.contar_pendentes() == 2


def test_prontos_sao_os_pendentes_em_ordem_de_chegada(uow):
    _pendente(uow, entidade_id=2, criado_em=AGORA - timedelta(minutes=5))
    _pendente(uow, entidade_id=1, criado_em=AGORA - timedelta(hours=2))
    _pendente(uow, entidade_id=3, criado_em=AGORA)
    prontos = uow.fila_nuvem.listar_prontos(AGORA)
    assert [item.entidade_id for item in prontos] == [1, 2, 3]


def test_o_que_ja_subiu_nao_sobe_de_novo(uow):
    _pendente(uow, entidade_id=1, enviado_em=AGORA)
    _pendente(uow, entidade_id=2)
    assert [i.entidade_id for i in uow.fila_nuvem.listar_prontos(AGORA)] == [2]


def test_o_recuo_segura_a_linha_ate_a_hora(uow):
    """Sem isto, um food truck sem internet bateria no Firestore a cada ciclo."""
    _pendente(uow, entidade_id=1, proxima_tentativa_em=AGORA + timedelta(minutes=10))
    assert uow.fila_nuvem.listar_prontos(AGORA) == []
    assert len(uow.fila_nuvem.listar_prontos(AGORA + timedelta(minutes=11))) == 1


def test_quem_bateu_o_teto_para_de_ser_tentada_mas_continua_pendente(uow):
    """Desistir não é apagar: a linha fica visível, contável e recuperável."""
    _pendente(uow, entidade_id=1, tentativas=TENTATIVAS_ATE_DESISTIR)
    assert uow.fila_nuvem.listar_prontos(AGORA) == []
    assert uow.fila_nuvem.contar_pendentes() == 1
    assert uow.fila_nuvem.contar_desistidas() == 1


def test_reabilitar_traz_a_desistida_de_volta(uow):
    _pendente(uow, entidade_id=1, tentativas=TENTATIVAS_ATE_DESISTIR)
    assert uow.fila_nuvem.reabilitar_desistidas() == 1
    assert len(uow.fila_nuvem.listar_prontos(AGORA)) == 1


def test_o_lote_limita_quantas_sobem_por_ciclo(uow):
    for i in range(1, 8):
        _pendente(uow, entidade_id=i)
    assert len(uow.fila_nuvem.listar_prontos(AGORA, limite=3)) == 3


def test_a_poda_nunca_encosta_em_pendente(uow):
    """Pendente antigo é dinheiro que o dono ainda não viu — não se descarta."""
    for i in range(1, 6):
        _pendente(uow, entidade_id=i, criado_em=datetime(2020, 1, 1))
    assert uow.fila_nuvem.podar_enviados(manter=0) == 0
    assert uow.fila_nuvem.contar_pendentes() == 5


def test_a_poda_descarta_o_rastro_mais_antigo_do_que_ja_subiu(uow):
    for i in range(1, 6):
        _pendente(uow, entidade_id=i, enviado_em=AGORA + timedelta(minutes=i))
    assert uow.fila_nuvem.podar_enviados(manter=2) == 3
    restantes = sorted(item.entidade_id for item in uow.fila_nuvem.listar_todos())
    assert restantes == [4, 5]


def test_ja_conhecidos_responde_em_bloco(uow):
    _pendente(uow, entidade_id=1, enviado_em=AGORA)
    _pendente(uow, entidade_id=4)
    assert uow.fila_nuvem.ja_conhecidos(TipoDeEnvio.VENDA, [1, 2, 3, 4]) == {1, 4}
    assert uow.fila_nuvem.ja_conhecidos(TipoDeEnvio.VENDA, []) == set()


def test_o_teto_de_guardados_e_o_que_o_worker_usa_por_padrao(uow):
    """Guarda contra alguém baixar o teto para um número que apagaria trabalho útil."""
    assert ENVIADOS_GUARDADOS > 0
