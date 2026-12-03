#!/usr/bin/env python3
"""Prepara o ambiente de TESTE (e de apresentação) do caixa, sem tocar no banco de trabalho.

O que faz, nesta ordem:

1. Cria uma pasta de dados SEPARADA (`~/.sistema_lanchonete_teste`) e nela um banco novo,
   pelos mesmos três passos do boot do programa (provisionar, migrar, semear com o cardápio
   de demonstração). O banco de trabalho (`~/.sistema_lanchonete`) NÃO é tocado.
2. Gera um histórico de vendas pelos serviços de verdade (pedido, pagamento, caixa), e não
   com linhas soltas no banco: totais, troco e conferência de caixa saem coerentes. São
   semanas de manhã e tarde, com pedidos do totem e do balcão, alguns cancelados com
   motivo, falta e sobra no caixa — o app tem o que mostrar nos relatórios.
3. Opcional (`--com-fila`): deixa pedidos de hoje na fila (aguardando e em preparo).
4. Um ensaio do espelho com uma nuvem de MEMÓRIA, que mostra o que o caixa publicaria, sem
   enviar nada para lugar nenhum.

Trava de segurança: só trabalha numa pasta cujo nome termina em `_teste`, e nunca na pasta
de desenvolvimento. Para recomeçar do zero use `--recriar` (apaga só o banco de teste).

    python tools/ambiente_de_teste.py               # cria e popula
    python tools/ambiente_de_teste.py --recriar     # apaga o banco de teste e refaz
    SISTEMA_LANCHONETE_DB=~/.sistema_lanchonete_teste/sistema_lanchonete.db sistema-lanchonete
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import uuid
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

PASTA_DE_DESENVOLVIMENTO = Path.home() / ".sistema_lanchonete"
PASTA_DE_TESTE = Path.home() / ".sistema_lanchonete_teste"
NOME_DO_BANCO = "sistema_lanchonete.db"

# A Senha Operacional (Gerente) de fábrica: a que o seed grava e a que cancelar e quitar pedem.
PIN = "26407200"

CENT = Decimal("0.01")

MOTIVOS_DE_CANCELAMENTO = ("Cliente desistiu", "Pedido duplicado", "Cliente não veio pagar")


def dinheiro(valor: float | Decimal) -> Decimal:
    return Decimal(str(valor)).quantize(CENT, ROUND_HALF_UP)


def _validar_pasta(pasta: Path) -> Path:
    pasta = pasta.expanduser().resolve()
    if pasta == PASTA_DE_DESENVOLVIMENTO.resolve():
        sys.exit("Recusado: esta é a pasta de TRABALHO do PDV, não a de teste.")
    if not pasta.name.endswith("_teste"):
        sys.exit(f"Recusado: o nome da pasta de teste precisa terminar em '_teste' (veio '{pasta.name}').")
    return pasta


def _subir_o_banco() -> None:
    """Os mesmos três passos do boot (`main.py`): provisionar, migrar, semear."""
    from alembic import command
    from alembic.config import Config

    from sistema_lanchonete.core.banco_semente import PASTA_DA_SEMENTE, provisionar
    from sistema_lanchonete.core.caminhos import caminho_do_banco, recurso
    from sistema_lanchonete.repository.seed import run_seed

    provisionar(caminho_do_banco(), recurso(PASTA_DA_SEMENTE))
    config = Config(str(recurso("alembic.ini")))
    config.attributes["boot_do_app"] = True
    command.upgrade(config, "head")
    run_seed()


NOME_DA_LOJA_DE_TESTE = "Lanchonete Exemplo"


def _nomear_a_loja() -> None:
    """Dá nome à loja de teste, SE ainda não tem: o app do dono mostra esse nome no topo.

    Sem isto o espelho publica `loja: null` e o app cai no código do restaurante ("dev").
    Nunca sobrescreve um nome já cadastrado pela tela.
    """
    from sistema_lanchonete.repository.unit_of_work import UnitOfWork

    with UnitOfWork() as uow:
        config = uow.loja_config.obter()
        if config is not None and not (config.nome_loja or "").strip():
            config.nome_loja = NOME_DA_LOJA_DE_TESTE
            uow.commit()


def _ja_tem_vendas() -> bool:
    from sqlalchemy import func, select

    from sistema_lanchonete.domain.comanda import Comanda
    from sistema_lanchonete.domain.enums import StatusComanda
    from sistema_lanchonete.repository.unit_of_work import UnitOfWork

    with UnitOfWork() as uow:
        total = uow.session.scalar(
            select(func.count()).select_from(Comanda).where(Comanda.status == StatusComanda.FECHADA)
        )
        return bool(total)


# ---------------------------------------------------------------------------
# O histórico
# ---------------------------------------------------------------------------


# segunda..sábado (domingo a faculdade fecha; sábado é meio período); índice = weekday()
_FATOR_SEMANAL = {0: 1.1, 1: 1.0, 2: 1.0, 3: 1.0, 4: 0.8, 5: 0.35, 6: 0.0}
# Feriado na faculdade: quase ninguém.
_FERIADOS = {(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (12, 25)}


def _popular(dias: int, semente: int, com_fila: bool = False) -> None:
    """Gera o histórico: `dias` dias fechados e o dia de hoje com o caixa aberto."""
    from sistema_lanchonete.domain.enums import FormaPagamento, PerfilUsuario, SituacaoPreparo, TipoMovimento
    from sistema_lanchonete.repository.unit_of_work import UnitOfWork
    from sistema_lanchonete.services.auth_service import AuthService
    from sistema_lanchonete.services.caixa_service import CaixaService
    from sistema_lanchonete.services.comanda_service import ComandaService, ItemParaLancar
    from sistema_lanchonete.services.funcionario_service import FuncionarioService
    from sistema_lanchonete.services.pagamento_service import PagamentoService

    rng = random.Random(semente)
    agora = datetime.now().replace(microsecond=0)
    hoje = agora.date()

    with UnitOfWork() as uow:
        auth = AuthService(uow)
        gerente = next(u for u in uow.usuarios.listar_ativos() if u.perfil is PerfilUsuario.GERENTE)
        auth.login_como(gerente.id, PIN)
        comandas = ComandaService(uow, auth)
        pagamentos = PagamentoService(uow, auth, comandas, FuncionarioService(uow, auth))
        caixas = CaixaService(uow, auth)

        # --- cardápio com popularidade e custo: alguns produtos sem custo, de propósito
        produtos = [p for p in uow.produtos.listar_para_lancamento() if p.preco > 0]
        rng.shuffle(produtos)
        pesos = [1 / (i + 1) ** 0.8 for i in range(len(produtos))]
        for i, p in enumerate(produtos):
            if p.custo is None and i % 9 != 8:
                p.custo = dinheiro(Decimal(p.preco) * Decimal(str(rng.uniform(0.25, 0.65))))
        uow.commit()

        # ------------------------------------------------------------------
        def hora_da_venda(dia):
            # Dois picos: o café da manhã e o intervalo da tarde.
            centro = rng.choice([9.6, 9.6, 15.4])
            h = min(17.6, max(7.2, rng.gauss(centro, 1.3)))
            return datetime.combine(dia, time(int(h), int((h % 1) * 60), rng.randint(0, 59)))

        def pagar(comanda) -> None:
            total = comandas.calcular_total_a_pagar(comanda.id)
            if rng.random() < 0.30:  # dinheiro, quase sempre com troco
                pagamentos.registrar(comanda.id, FormaPagamento.DINHEIRO, Decimal(math.ceil(total / 5) * 5))
                return
            forma = rng.choices(
                [FormaPagamento.PIX, FormaPagamento.DEBITO, FormaPagamento.CREDITO], [0.60, 0.25, 0.15]
            )[0]
            pagamentos.registrar(comanda.id, forma, total)

        def datar(comanda, abertura, fechamento, cancelada=False) -> None:
            comanda.aberta_em = abertura
            if cancelada:
                comanda.cancelada_em = fechamento
            else:
                comanda.fechada_em = fechamento
                if comanda.preparo is SituacaoPreparo.EM_PREPARO:
                    comanda.preparo = SituacaoPreparo.ENTREGUE
                    comanda.entregue_em = fechamento + timedelta(minutes=rng.randint(3, 12))
            for item in comanda.itens:
                item.lancado_em = abertura
                if item.cancelado:
                    item.cancelado_em = fechamento
            for pg in comanda.pagamentos:
                pg.registrado_em = fechamento
            uow.commit()

        def novo_pedido():
            quantos = rng.choices([1, 2, 3], [0.55, 0.35, 0.10])[0]
            itens = [
                ItemParaLancar(p.id, rng.choices([1, 2], [0.85, 0.15])[0])
                for p in {p.id: p for p in rng.choices(produtos, pesos, k=quantos)}.values()
            ]
            nome = rng.choice([None, None, "Ana", "Bruno", "Carla", "Davi", "Elisa", "Fábio", "Gabi"])
            if rng.random() < 0.7:
                return comandas.criar_pedido_totem(itens, str(uuid.uuid4()), nome_cliente=nome).comanda
            return comandas.criar_pedido_balcao(itens, nome_cliente=nome)

        def vender(dia, ate=None) -> None:
            abertura = hora_da_venda(dia) if ate is None else ate - timedelta(minutes=rng.randint(5, 180))
            fechamento = abertura + timedelta(minutes=rng.randint(1, 6))
            comanda = novo_pedido()
            if rng.random() < 0.03:  # pedido que nunca foi pago: cancelado com motivo
                comandas.cancelar(comanda.id, rng.choice(MOTIVOS_DE_CANCELAMENTO), PIN)
                datar(comanda, abertura, fechamento, cancelada=True)
                return
            pagar(comanda)
            datar(comanda, abertura, fechamento)

        def fechar_caixa(caixa, agora_do_dia) -> None:
            resumo = caixas.resumo(caixa.id)
            esperado, maquininha = resumo.saldo_esperado, resumo.total_maquininha
            sorteio = rng.random()
            dif = Decimal("0")
            if sorteio < 0.12:
                dif = -dinheiro(rng.uniform(2, 20))
            elif sorteio < 0.20:
                dif = dinheiro(rng.uniform(1, 10))
            fechado = caixas.fechar(
                caixa.id, max(Decimal("0"), esperado + dif), maquininha,
                observacao="Faltou troco no fim da tarde" if dif < 0 else None,
            )
            fechado.fechado_em = agora_do_dia

        def abrir_caixa(abertura):
            caixa = caixas.abrir(Decimal("100.00"))
            caixa.aberto_em = abertura
            caixa.numero_sequencial_dia = 1
            uow.commit()
            return caixa

        def movimentos(caixa, dia) -> None:
            """Despesa e sangria SÓ do dinheiro que há na gaveta: o caixa recusa contar um valor negativo."""
            disponivel = lambda: caixas.resumo(caixa.id).saldo_esperado  # noqa: E731
            if rng.random() < 0.40 and disponivel() > Decimal("60"):
                valor = min(dinheiro(rng.uniform(15, 60)), disponivel() - Decimal("30"))
                m = caixas.registrar_movimento(TipoMovimento.DESPESA, valor, rng.choice(["Gás", "Guardanapos", "Copos"]))
                m.registrado_em = datetime.combine(dia, time(11, rng.randint(0, 59)))
            if rng.random() < 0.35 and disponivel() > Decimal("150"):
                valor = min(dinheiro(rng.uniform(100, 250)), disponivel() - Decimal("50"))
                m = caixas.registrar_movimento(TipoMovimento.SANGRIA, valor, "Sangria do almoço")
                m.registrado_em = datetime.combine(dia, time(12, rng.randint(0, 59)))
            uow.commit()

        # ------------------------------------------------------------------
        for atras in range(dias, 0, -1):
            dia = hoje - timedelta(days=atras)
            if dia.weekday() == 6:  # domingo: a faculdade fecha
                continue
            progresso = (dias - atras) / max(dias, 1)
            caixa = abrir_caixa(datetime.combine(dia, time(7, 0)))
            fator = _FATOR_SEMANAL[dia.weekday()] * (1.0 + 0.2 * progresso)
            if (dia.month, dia.day) in _FERIADOS:
                fator *= 0.2
            for _ in range(max(5, round(rng.randint(60, 110) * fator))):
                vender(dia)
            movimentos(caixa, dia)
            fechar_caixa(caixa, datetime.combine(dia, time(18, 5)))
            uow.commit()

        # o dia de hoje: um caixa ABERTO, com algumas vendas até agora
        abrir_caixa(agora - timedelta(hours=4))
        for _ in range(12):
            vender(hoje, ate=agora)
        uow.commit()

        if com_fila:
            # A fila da apresentação: dois aguardando pagamento e um em preparo.
            for _ in range(2):
                novo_pedido()
            preparo = [p for p in produtos if p.tipo_atendimento.value == "PREPARO_LOCAL"]
            if preparo:
                pedido = comandas.criar_pedido_balcao([ItemParaLancar(preparo[0].id, 1)], nome_cliente="Bia")
                pagamentos.registrar(pedido.id, FormaPagamento.PIX, comandas.calcular_total_a_pagar(pedido.id))
            uow.commit()


# ---------------------------------------------------------------------------
# O relatório e o ensaio do espelho
# ---------------------------------------------------------------------------


def _relatorio() -> None:
    from sqlalchemy import func, select

    from sistema_lanchonete.domain.caixa import Caixa
    from sistema_lanchonete.domain.comanda import Comanda
    from sistema_lanchonete.domain.enums import StatusComanda
    from sistema_lanchonete.repository.unit_of_work import UnitOfWork

    with UnitOfWork() as uow:
        s = uow.session
        n = lambda status: s.scalar(select(func.count()).select_from(Comanda).where(Comanda.status == status))  # noqa: E731
        print(f"  vendas fechadas : {n(StatusComanda.FECHADA)}")
        print(f"  vendas canceladas: {n(StatusComanda.CANCELADA)}")
        print(f"  turnos          : {s.scalar(select(func.count()).select_from(Caixa))}")


def _ensaiar_o_espelho() -> None:
    """O que o PDV publicaria, com uma nuvem de MEMÓRIA: nada sai deste computador."""
    from sistema_lanchonete.nuvem.cliente import ClienteDeMemoria
    from sistema_lanchonete.nuvem.metricas import PublicadorDeMetricas
    from sistema_lanchonete.repository.unit_of_work import UnitOfWork

    nuvem = ClienteDeMemoria()
    with UnitOfWork() as uow:
        publicador = PublicadorDeMetricas(uow, nuvem, "dev")
        for _ in range(40):  # o histórico antigo sobe de 10 dias por ciclo
            if publicador.publicar(datetime.now()) == 0:
                break

    docs = nuvem.documentos
    por_tipo: dict[str, int] = {}
    for (_, doc_id), doc in docs.items():
        por_tipo[doc.get("tipo", doc_id)] = por_tipo.get(doc.get("tipo", doc_id), 0) + 1
    print("  documentos que seriam publicados:", dict(sorted(por_tipo.items())))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pasta", type=Path, default=PASTA_DE_TESTE)
    p.add_argument("--dias", type=int, default=30, help="quantos dias de histórico (padrão 30)")
    p.add_argument("--semente", type=int, default=7, help="muda os números sorteados")
    p.add_argument("--recriar", action="store_true", help="apaga o banco de TESTE e refaz")
    p.add_argument("--com-fila", action="store_true", help="deixa pedidos de hoje na fila (aguardando e em preparo)")
    p.add_argument("--sem-ensaio", action="store_true", help="não ensaia o espelho com nuvem de memória")
    a = p.parse_args()

    pasta = _validar_pasta(a.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    # ANTES de importar o programa: é a variável que decide qual banco ele abre.
    os.environ["SISTEMA_LANCHONETE_DB"] = str(pasta / NOME_DO_BANCO)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    if a.recriar:
        for sufixo in ("", "-wal", "-shm"):
            (pasta / f"{NOME_DO_BANCO}{sufixo}").unlink(missing_ok=True)
        print(f"Banco de teste apagado em {pasta}.")

    print(f"Pasta de teste: {pasta}")
    print("1/4 Subindo o banco (provisionar, migrar, semear)…")
    _subir_o_banco()
    _nomear_a_loja()
    if _ja_tem_vendas():
        print("O banco de teste já tem vendas. Use --recriar para refazer do zero.")
    else:
        print(f"2/4 Gerando {a.dias} dias de histórico (pode levar alguns minutos)…")
        _popular(a.dias, a.semente, com_fila=a.com_fila)
    print("3/4 O que ficou no banco de teste:")
    _relatorio()
    if not a.sem_ensaio:
        print("4/4 Ensaio do espelho (nuvem de memória, nada é enviado):")
        _ensaiar_o_espelho()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
