"""Monta o `FastAPI` do Núcleo. Uma função, sem estado de módulo.

`criar_app(abrir_contexto)` e não um `app = FastAPI()` no topo: o app global é a
receita padrão da internet e é a errada aqui — ele amarraria as rotas ao banco
de produção no momento do import, e a suíte não teria por onde entrar com o
banco em memória. Com a fábrica injetada, o mesmo app que roda no food truck
roda no pytest sem tocar em arquivo nenhum.

Sem CORS, sem middleware de log, sem `/docs` em produção: o único cliente desta
API é o app do atendente, na Wi-Fi fechada do food truck, e cada peça a mais é
superfície para manter numa máquina que precisa ser leve.
"""

from __future__ import annotations

from fastapi import FastAPI

from sistema_lanchonete.api import erros, rotas
from sistema_lanchonete.api.avisos import AvisarPedido, aviso_mudo
from sistema_lanchonete.api.contexto import AbridorDeContexto, abrir_contexto_de_producao
from sistema_lanchonete.api.schemas import VERSAO_CONTRATO

TITULO = "Núcleo do Projeto Turing — API local"


def criar_app(
    abrir_contexto: AbridorDeContexto = abrir_contexto_de_producao,
    avisar_pedido: AvisarPedido = aviso_mudo,
) -> FastAPI:
    """`avisar_pedido` é o caminho de volta (ver `api/avisos.py`): quem o
    preenche é o boot do PDV, com uma ponte do Qt. O padrão mudo é o que roda
    na suíte de contrato e num servidor sem janela do outro lado."""
    app = FastAPI(
        title=TITULO,
        version=str(VERSAO_CONTRATO),
        # A documentação interativa fica de pé: é de graça, roda só na rede
        # local e é por onde se confere uma rota do celular sem escrever
        # código. `redoc` sai porque seria a terceira página da mesma coisa.
        redoc_url=None,
    )
    app.state.abrir_contexto = abrir_contexto
    app.state.avisar_pedido = avisar_pedido
    erros.registrar_tratadores(app)
    app.include_router(rotas.roteador)
    return app
