"""A lista de funcionários, para a aba Funcionários do app do dono.

Só espelho. Quem cadastra, edita e demite continua sendo o PDV: o app pede
(`nuvem/pedidos.py`, tipos `FUNCIONARIO_*`) e o PDV aplica.

**Demitido não some do histórico.** Ele sai da lista do app (`ativo: false` é
filtrado pela tela) e deixa de entrar em métricas futuras, mas a linha continua
no banco, com as vendas e o consumo que gerou. Apagar a pessoa apagaria os
dashboards do passado.
"""

from __future__ import annotations

from datetime import datetime

TIPO = "EQUIPE"


def montar_equipe(funcionarios: list[dict], gerado_em: datetime) -> dict:
    """`funcionarios`: id, nome, cargo, telefone, turno_horario, ativo."""
    linhas = sorted(funcionarios, key=lambda f: (not f["ativo"], f["nome"].casefold(), f["id"]))
    return {
        "tipo": TIPO,
        "gerado_em": gerado_em.isoformat(timespec="seconds"),
        "funcionarios": [
            {
                "id": f["id"],
                "nome": f["nome"],
                "cargo": f["cargo"],
                "telefone": f["telefone"],
                "turno_horario": f["turno_horario"],
                "ativo": bool(f["ativo"]),
            }
            for f in linhas
        ],
    }
