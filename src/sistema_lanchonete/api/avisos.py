"""O caminho de volta: como o servidor avisa que chegou pedido do celular.

Este é o lado de cá da cerca. O servidor roda numa thread própria e **nada em
`api/` importa Qt** — a regra que a Fase 1 estabeleceu e que este módulo
preserva: o que sai daqui é um `Callable[[int], None]` comum, que o boot do PDV
preenche com uma ponte do Qt (`ui/ponte_do_servidor.py`) e a suíte preenche com
uma lista.

Por que um aviso e não a tela perguntando de tempos em tempos: um `QTimer`
recarregando o salão a cada poucos segundos gastaria consulta e repintura numa
máquina fraca o dia inteiro, em troca de um atraso que continuaria existindo. O
aviso custa zero enquanto ninguém pede nada pelo celular.

Por que ele **nunca levanta**: quando o aviso é disparado, a venda já está
gravada e o 201 já está decidido (a mesma regra da impressão, contrato §2). Um
ouvinte quebrado não pode virar um 500 sobre um pedido aceito — o app repetiria
o envio e o cliente ganharia a comanda duplicada. Falha de aviso é linha no
`sistema_lanchonete.log` e mais nada: o pior caso é o pai do Vitor ver o pedido novo só
quando recarregar a tela, que é exatamente como era antes desta fase.
"""

from __future__ import annotations

from collections.abc import Callable

# Recebe o `comanda_id` que acabou de mudar. Só o id: quem quiser o conteúdo
# lê do banco na thread do Qt, com a `Session` de lá. Mandar objeto do
# SQLAlchemy por aqui seria atravessar `Session` entre threads, que é o defeito
# que `api/contexto.py` existe para evitar.
AvisarPedido = Callable[[int], None]


def aviso_mudo(_comanda_id: int) -> None:
    """O padrão: ninguém ouvindo. É o caso da suíte de contrato e do servidor
    subindo sem PDV — o pedido é gravado e impresso do mesmo jeito."""


def avisar_sem_quebrar(avisar: AvisarPedido, comanda_id: int) -> None:
    """Dispara o aviso engolindo qualquer falha para o log. Ver o cabeçalho."""
    try:
        avisar(comanda_id)
    except Exception:  # noqa: BLE001 — ver a docstring do módulo: o 201 já foi decidido
        from sistema_lanchonete.core.resilience import logger_do_app

        logger_do_app().exception(
            "Falha ao avisar o PDV do pedido %s vindo do app do atendente", comanda_id
        )
