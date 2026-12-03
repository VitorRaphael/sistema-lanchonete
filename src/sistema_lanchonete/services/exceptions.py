"""Erros de negócio da aplicação.

Porte direto do pacote `exception` do Gestor Comercial Java. Lá cada uma
virava um status HTTP; aqui, num app desktop, cada uma vira um tipo de
diálogo diferente na UI — mas a separação continua valendo, porque
"produto não encontrado" e "PIN não é de gerente" pedem respostas
diferentes na tela.
"""


class SistemaLanchoneteError(Exception):
    """Raiz de todo erro previsto. A UI pode capturar só esta e mostrar a mensagem."""


class RegraDeNegocioError(SistemaLanchoneteError):
    """Operação viola uma regra do negócio (lançar item em comanda fechada, abrir caixa com outro aberto)."""


class RecursoNaoEncontradoError(SistemaLanchoneteError):
    """Entidade buscada por id não existe."""


class NaoAutorizadoError(SistemaLanchoneteError):
    """PIN inválido ou nenhum funcionário logado."""


class AcessoNegadoError(SistemaLanchoneteError):
    """Funcionário existe e o PIN confere, mas o perfil não permite a ação."""


class TurnoAnteriorPendenteError(RegraDeNegocioError):
    """Existe um caixa ABERTO de um turno anterior — abrir outro exige
    fechamento cego (Senha Master ou Operacional) antes (§3.1)."""


class AtendenteIndisponivelError(RegraDeNegocioError):
    """O `funcionario_id` de um pedido do celular é de alguém desativado ou
    excluído no PDV (B2.2). Sai como 409 com código próprio para o app voltar
    à escolha de quem está atendendo sem confundir com as outras recusas."""
