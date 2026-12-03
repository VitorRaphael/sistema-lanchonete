from __future__ import annotations

from types import TracebackType

from sqlalchemy.orm import Session

from sistema_lanchonete.repository.base import SessionLocal
from sistema_lanchonete.repository.caixa_repository import CaixaRepository
from sistema_lanchonete.repository.categoria_repository import CategoriaRepository
from sistema_lanchonete.repository.combo_item_repository import ComboItemRepository
from sistema_lanchonete.repository.comanda_repository import ComandaRepository
from sistema_lanchonete.repository.consumo_sessao_assinatura_repository import (
    ConsumoSessaoAssinaturaRepository,
)
from sistema_lanchonete.repository.fila_impressao_repository import FilaImpressaoRepository
from sistema_lanchonete.repository.fila_nuvem_repository import FilaNuvemRepository
from sistema_lanchonete.repository.pedido_remoto_repository import PedidoRemotoRepository
from sistema_lanchonete.repository.funcionario_repository import FuncionarioRepository
from sistema_lanchonete.repository.idempotencia_repository import IdempotenciaRepository
from sistema_lanchonete.repository.impressora_repository import ImpressoraRepository
from sistema_lanchonete.repository.item_comanda_repository import ItemComandaRepository
from sistema_lanchonete.repository.loja_config_repository import LojaConfigRepository
from sistema_lanchonete.repository.mesa_repository import MesaRepository
from sistema_lanchonete.repository.movimento_caixa_repository import MovimentoCaixaRepository
from sistema_lanchonete.repository.pagamento_repository import PagamentoRepository
from sistema_lanchonete.repository.preferencia_repository import PreferenciaRepository
from sistema_lanchonete.repository.produto_repository import ProdutoRepository
from sistema_lanchonete.repository.quitacao_consumo_repository import QuitacaoConsumoRepository
from sistema_lanchonete.repository.subcategoria_repository import SubcategoriaRepository
from sistema_lanchonete.repository.usuario_repository import UsuarioRepository
from sistema_lanchonete.repository.vitrine_repository import VitrineRepository


class UnitOfWork:
    """Agrupa todos os repositories em cima de uma única Session.

    Existe por causa de operações que mexem em mais de uma entidade de uma vez
    — registrar pagamento fecha a comanda e libera a mesa. Ou as três coisas
    são gravadas, ou nenhuma é: `commit()` no fim do service, `rollback()` se
    qualquer regra estourar.

    O app desktop cria **um** UnitOfWork no boot e ele vive o processo inteiro:
    é um único usuário numa única máquina, então a Session serve de cache e
    evita reabrir conexão a cada clique (RNF de desempenho).
    """

    def __init__(self, session: Session | None = None) -> None:
        self._session_propria = session is None
        self.session = session if session is not None else SessionLocal()

        self.usuarios = UsuarioRepository(self.session)
        self.funcionarios = FuncionarioRepository(self.session)
        self.mesas = MesaRepository(self.session)
        self.comandas = ComandaRepository(self.session)
        self.itens = ItemComandaRepository(self.session)
        self.produtos = ProdutoRepository(self.session)
        self.categorias = CategoriaRepository(self.session)
        self.subcategorias = SubcategoriaRepository(self.session)
        self.combo_itens = ComboItemRepository(self.session)
        self.pagamentos = PagamentoRepository(self.session)
        self.caixas = CaixaRepository(self.session)
        self.movimentos = MovimentoCaixaRepository(self.session)
        self.quitacoes = QuitacaoConsumoRepository(self.session)
        self.assinaturas_consumo = ConsumoSessaoAssinaturaRepository(self.session)
        self.impressoras = ImpressoraRepository(self.session)
        self.fila_impressao = FilaImpressaoRepository(self.session)
        self.fila_nuvem = FilaNuvemRepository(self.session)
        self.pedidos_remotos = PedidoRemotoRepository(self.session)
        self.idempotencia = IdempotenciaRepository(self.session)
        self.loja_config = LojaConfigRepository(self.session)
        self.preferencias = PreferenciaRepository(self.session)
        self.vitrine = VitrineRepository(self.session)

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

    def renovar_leitura(self) -> bool:
        """Descarta o que esta Session leu, para enxergar o que OUTRO processo gravou.

        Existe por causa do servidor da rede local (V2): o pedido do celular é
        gravado numa `Session` própria, noutra thread, e esta aqui — que vive o
        processo inteiro — não o veria por **duas** razões que se somam. O mapa
        de identidade devolve a instância que já está na memória sem reler a
        linha, e, pior, o SQLite mantém a leitura dentro de uma transação
        aberta: enquanto ela não termina, a consulta nova continua vendo o
        banco como ele era quando a primeira leitura aconteceu. `expire_all()`
        sozinho resolveria o primeiro e não o segundo — a tela recarregaria com
        SQL de verdade e traria os mesmos dados velhos.

        `rollback()` fecha a transação e expira tudo de uma vez. Ele só pode
        rodar com a Session limpa: se houver gravação pendente, desfazê-la aqui
        seria perder trabalho do operador que está no meio de um gesto. Nesse
        caso devolve `False` e **não** renova — a tela segue como estava, que é
        exatamente o comportamento anterior a esta fase (o pedido novo aparece
        na próxima recarga), e ninguém perde nada.
        """
        if self.session.new or self.session.dirty or self.session.deleted:
            return False
        self.session.rollback()
        return True

    def fechar(self) -> None:
        if self._session_propria:
            self.session.close()

    def __enter__(self) -> UnitOfWork:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc_type is not None:
            self.rollback()
        self.fechar()
