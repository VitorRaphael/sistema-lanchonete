"""O token que separa o celular do garçom de qualquer outro aparelho do Wi-Fi.

O Núcleo sobe um servidor HTTP em `0.0.0.0` enquanto o PDV está aberto (V2
Fase 1). Rede fechada de food truck não tem TLS nem login de usuário no
celular, então o que prova "este aparelho foi pareado pelo dono" é um segredo
opaco: o app o recebe uma vez, lendo o QR na tela do PDV, e o repete no header
`X-Token-Atendente` em toda chamada. Ver `docs/mobile/contrato-da-api.md`.

**Um de cada vez, de propósito.** Gerar um token novo invalida o anterior, e é
essa a ferramenta do dono quando um celular some ou sai da equipe: ele reabre a
tela de pareamento, gera outro QR e os aparelhos antigos param de ser aceitos
na hora. Uma lista de tokens ativos daria um botão a mais para o pai do Vitor
entender, e nenhum ganho — há um celular de atendente no food truck.

O token mora em `preferencias`, chave `token_atendente`, e não numa tabela
própria: é exatamente o tipo de estado leve para o qual a tabela foi feita (ver
`domain/preferencia.py`) e assim ele viaja na cópia de segurança junto com o
resto — trocar o `.db` de máquina não desparea o celular.

**Guardado em claro, e isto é uma decisão, não um esquecimento.** As senhas da
loja são hash porque são digitadas por gente e reaproveitadas noutros lugares;
este é um valor aleatório de 32 bytes que o PDV precisa conseguir MOSTRAR de
novo — o QR tem que poder ser reaberto para parear o segundo celular sem
desparear o primeiro. Um hash aqui obrigaria a gerar um token novo a cada
abertura da tela. Quem tem o arquivo do banco já tem o banco inteiro; o que o
token protege é a rede, não o disco.
"""

from __future__ import annotations

from enum import Enum
import hmac
import secrets

from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.transacao import transacional

# `token_urlsafe(32)` devolve 43 caracteres de A-Z, a-z, 0-9, `-` e `_` — 256
# bits de entropia, e todos eles seguros dentro da URL `sistemalanchonete://` do
# QR sem escapar nada. Cabe folgado nos 255 de `preferencias.valor`.
BYTES_DO_TOKEN = 32

# As chaves na tabela `preferencias`. Constantes e não literais soltos, pelo
# mesmo motivo das outras (ver `preferencia_repository.py`): o nome digitado
# errado de um lado não daria erro — a leitura devolveria `None` e o servidor
# se comportaria como se ninguém nunca tivesse pareado, calado.
TOKEN_ATENDENTE = "token_atendente"
TOKEN_TOTEM = "token_totem"
# O do app do dono ("Bater pedidos", 2026-11-25): sem QR. O Núcleo o gera
# sozinho (`token_do_dono`) e o espelho o entrega pela nuvem, só à conta do dono.
TOKEN_DONO = "token_dono"


class Papel(str, Enum):
    """Papel do aparelho pareado na rede local."""

    ATENDENTE = "atendente"
    TOTEM = "totem"
    DONO = "dono"


_CHAVE_POR_PAPEL: dict[Papel, str] = {
    Papel.ATENDENTE: TOKEN_ATENDENTE,
    Papel.TOTEM: TOKEN_TOTEM,
    Papel.DONO: TOKEN_DONO,
}


@transacional
class PareamentoService:
    """Gera, revoga e confere os tokens dos aparelhos pareados por papel."""

    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def token_atual(self, papel: Papel = Papel.ATENDENTE) -> str | None:
        """O token em vigor do papel, ou `None` se nunca foi gerado (ou foi revogado)."""
        return self.uow.preferencias.obter(_CHAVE_POR_PAPEL[papel])

    def existe_token(self, papel: Papel | None = None) -> bool:
        """`True` se existe token para o papel (ou para qualquer papel quando `papel=None`)."""
        if papel is not None:
            return self.token_atual(papel) is not None
        return any(self.token_atual(p) is not None for p in Papel)

    def gerar(self, papel: Papel = Papel.ATENDENTE) -> str:
        """Cria um token novo para `papel` e **descarta o anterior** desse papel.

        Devolve o valor para a tela desenhar o QR. Commit próprio: gerar token
        não faz parte de nenhuma outra operação, e o QR não pode ser mostrado
        antes de o servidor já aceitar aquele valor.
        """
        token = secrets.token_urlsafe(BYTES_DO_TOKEN)
        self.uow.preferencias.definir(_CHAVE_POR_PAPEL[papel], token)
        self.uow.commit()
        return token

    def token_do_dono(self) -> str:
        """O token do dono, gerado na primeira vez que alguém pede.

        Não tem tela: o dono nunca o vê nem o digita. Ele só muda se alguém
        revogar (`revogar(Papel.DONO)`), e aí o espelho publica o novo.
        """
        atual = self.token_atual(Papel.DONO)
        return atual if atual is not None else self.gerar(Papel.DONO)

    def revogar(self, papel: Papel = Papel.ATENDENTE) -> None:
        """Apaga o token de `papel` sem afetar os outros papéis."""
        self.uow.preferencias.remover_chave(_CHAVE_POR_PAPEL[papel])
        self.uow.commit()

    def papel_do_token(self, token: str | None) -> Papel | None:
        """Descobre o papel dono do token, ou `None` se ausente/inválido.

        `compare_digest` em todos os papéis: evita vazar por tempo qual papel
        ou quantos caracteres já bateram.
        """
        if not token:
            return None
        encontrado: Papel | None = None
        for papel in Papel:
            atual = self.token_atual(papel)
            if atual is not None and hmac.compare_digest(atual, token):
                encontrado = papel
        return encontrado

    def confere(self, token: str | None) -> bool:
        """Atalho legado: `True` só se o token bater com o do atendente."""
        return self.papel_do_token(token) is Papel.ATENDENTE
