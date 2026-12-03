"""A chave da rede local que o app do dono usa para "Bater pedidos" (2026-11-25).

O garçom pareia lendo o QR na tela do PDV. O dono não: o app dele já lê tudo da
nuvem, então o Núcleo publica ali o endereço do servidor local e o token do papel
`dono` (`restaurantes/{id}/rede/local`). O app guarda o que leu e só volta aqui
quando o Núcleo recusa o token ou não responde no endereço guardado.

**A venda continua sem internet.** A nuvem só ENTREGA a chave; o pedido vai do
celular ao PDV pela Wi-Fi, como o do garçom. Sem internet, o app usa a última
chave que guardou.

**Quem lê.** A regra que já existe para `restaurantes/{id}/**`: só a conta
ligada àquele restaurante. Mesmo vazada, a chave só funciona dentro da Wi-Fi
da loja.

Sobe só quando muda (endereço novo por DHCP, token revogado), e nunca levanta:
falha aqui é linha no log, como no resto do espelho.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from sistema_lanchonete.core.resilience import logger_do_app
from sistema_lanchonete.nuvem.cliente import ClienteDaNuvem, ErroDaNuvem
from sistema_lanchonete.nuvem.documentos import instante
from sistema_lanchonete.repository.unit_of_work import UnitOfWork
from sistema_lanchonete.services.pareamento_service import PareamentoService

COLECAO = "rede"
DOCUMENTO = "local"


class PublicadorDaRedeLocal:
    def __init__(
        self,
        uow: UnitOfWork,
        cliente: ClienteDaNuvem,
        restaurante_id: str,
        url_da_rede: Callable[[], str | None],
    ) -> None:
        self._uow = uow
        self._cliente = cliente
        self._colecao = f"restaurantes/{restaurante_id}/{COLECAO}"
        self._url_da_rede = url_da_rede
        self._enviado: tuple[str, str] | None = None

    def publicar(self, agora: datetime) -> int:
        """Devolve 1 se subiu, 0 se não havia o que subir ou a rede falhou."""
        try:
            url = self._url_da_rede()
            if not url:
                return 0  # o servidor local não subiu: não há onde bater pedido
            token = PareamentoService(self._uow).token_do_dono()
        except Exception:  # noqa: BLE001
            logger_do_app().exception("A chave da rede local não foi montada")
            self._uow.rollback()
            return 0
        if self._enviado == (url, token):
            return 0
        documento = {"url": url, "token": token, "atualizado_em": instante(agora)}
        try:
            self._cliente.enviar(self._colecao, DOCUMENTO, documento)
        except ErroDaNuvem as erro:
            logger_do_app().info("A chave da rede local não subiu: %s", erro)
            return 0
        self._enviado = (url, token)
        return 1
