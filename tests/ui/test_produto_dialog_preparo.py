"""O formulário de produto mostra e devolve se o item vai para a chapa."""

from __future__ import annotations

from sistema_lanchonete.domain.enums import TipoAtendimento
from sistema_lanchonete.ui.views.cardapio_view import _ProdutoDialog


def test_novo_produto_vem_desmarcado_e_devolve_pronto(qapp, categoria):
    dialogo = _ProdutoDialog("Novo produto", [categoria])
    try:
        assert not dialogo.campo_vai_para_a_chapa.isChecked()
        assert dialogo.resultado().tipo_atendimento is TipoAtendimento.PRONTO
    finally:
        dialogo.deleteLater()


def test_produto_da_chapa_vem_marcado_e_desmarcar_devolve_pronto(qapp, categoria):
    dialogo = _ProdutoDialog(
        "Editar produto", [categoria], tipo_atendimento_inicial=TipoAtendimento.PREPARO_LOCAL
    )
    try:
        assert dialogo.campo_vai_para_a_chapa.isChecked()
        assert dialogo.resultado().tipo_atendimento is TipoAtendimento.PREPARO_LOCAL
        dialogo.campo_vai_para_a_chapa.setChecked(False)
        assert dialogo.resultado().tipo_atendimento is TipoAtendimento.PRONTO
    finally:
        dialogo.deleteLater()
