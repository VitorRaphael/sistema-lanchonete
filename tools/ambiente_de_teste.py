#!/usr/bin/env python3
"""Prepara o ambiente de TESTE do PDV, para exercitar o app inteiro antes da loja.

O que faz, nesta ordem:

1. Cria uma pasta de dados SEPARADA (`~/.sistema_lanchonete_teste`) e nela um banco novo,
   pelos mesmos três passos do boot do programa (provisionar, migrar, semear). O banco de
   trabalho do Vitor (`~/.sistema_lanchonete`) NÃO é tocado.
2. Gera um histórico de vendas pelos serviços de verdade (comanda, pagamento, caixa), e não
   com linhas soltas no banco: totais, troco e conferência de caixa saem coerentes. São
   semanas de vendas com falta e sobra no caixa, cancelamentos, consumo de funcionário e
   um ritmo diferente para cada atendente — o app tem o que mostrar em todas as abas.
3. Opcional: escreve o `nuvem.json` de teste (restaurante `dev`).
4. Opcional: um ensaio do espelho com uma nuvem de MEMÓRIA, que mostra o que o PDV
   publicaria, sem enviar nada para lugar nenhum.

Trava de segurança: só trabalha numa pasta cujo nome termina em `_teste`, e nunca na pasta
de desenvolvimento. Para recomeçar do zero use `--recriar` (apaga só o banco de teste).

    python tools/ambiente_de_teste.py               # cria e popula
    python tools/ambiente_de_teste.py --recriar     # apaga o banco de teste e refaz
    python tools/ambiente_de_teste.py --nuvem       # também escreve o nuvem.json (dev)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

PASTA_DE_DESENVOLVIMENTO = Path.home() / ".sistema_lanchonete"
PASTA_DE_TESTE = Path.home() / ".sistema_lanchonete_teste"
NOME_DO_BANCO = "sistema_lanchonete.db"

# A Senha Operacional (Gerente) de fábrica: a que o seed grava e a que cancelar e quitar pedem.
PIN = "26407200"
ASSINATURA = '{"v":1,"w":400,"h":150,"tracos":[[[10,90],[50,60],[90,110],[130,70]]]}'

CENT = Decimal("0.01")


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


def _importar_cardapio_real(pasta: Path) -> None:
    """Troca o cardápio de exemplo (seed) pelo REAL do banco de trabalho, com as fotos.

    O banco de trabalho é aberto em modo SOMENTE LEITURA. Entram só categorias e subcategorias
    não arquivadas, os produtos não arquivados e as composições de combo cujas duas pontas
    entraram — com os MESMOS ids, para fotos e nomes baterem com o PDV da loja. As vendas
    geradas depois usam estes produtos, então rankings e fotos do app falam do cardápio real.
    """
    import shutil
    import sqlite3

    trabalho = Path.home() / ".sistema_lanchonete"
    if pasta.resolve() == trabalho.resolve():
        raise SystemExit("Recusado: o destino é o banco de trabalho.")
    origem = sqlite3.connect(f"file:{trabalho / NOME_DO_BANCO}?mode=ro", uri=True)
    banco = sqlite3.connect(pasta / NOME_DO_BANCO)
    banco.execute("PRAGMA foreign_keys = OFF")
    impressoras = {i for (i,) in banco.execute("select id from impressoras")}

    def colunas(conexao, tabela):
        return [c[1] for c in conexao.execute(f"pragma table_info({tabela})")]

    def copiar(tabela, linhas_sql, ajuste=None):
        cols = [c for c in colunas(origem, tabela) if c in colunas(banco, tabela)]
        linhas = origem.execute(f"select {', '.join(cols)} from {tabela} where {linhas_sql}").fetchall()
        if ajuste:
            linhas = [ajuste(cols, list(l)) for l in linhas]
        banco.executemany(
            f"insert into {tabela} ({', '.join(cols)}) values ({', '.join('?' * len(cols))})", linhas
        )
        return len(linhas)

    for tabela in ("combo_itens", "produtos", "subcategorias", "categorias"):
        banco.execute(f"delete from {tabela}")

    def sem_impressora_inexistente(cols, linha):
        i = cols.index("impressora_id")
        if linha[i] not in impressoras:
            linha[i] = None
        return linha

    copiar("categorias", "arquivado = 0", sem_impressora_inexistente)
    copiar("subcategorias", "categoria_id in (select id from categorias where arquivado = 0)")
    n = copiar("produtos", "arquivado = 0 and categoria_id in (select id from categorias where arquivado = 0)")
    copiar(
        "combo_itens",
        "combo_id in (select id from produtos where arquivado = 0) and produto_id in (select id from produtos where arquivado = 0)",
    )
    banco.commit()

    fotos = pasta / "uploads" / "thumbnails"
    fotos.mkdir(parents=True, exist_ok=True)
    copiadas = 0
    for (imagem,) in banco.execute("select imagem_path from produtos where imagem_path is not null and imagem_path != ''"):
        arquivo = trabalho / "uploads" / "thumbnails" / imagem
        if arquivo.is_file():
            shutil.copy2(arquivo, fotos / imagem)
            copiadas += 1
    banco.close()
    origem.close()
    print(f"  cardápio real importado: {n} produtos, {copiadas} fotos copiadas.")


NOME_DA_LOJA_DE_TESTE = "Scooby Lanches"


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


# terça..domingo (segunda a loja fecha); índice = weekday()
_FATOR_SEMANAL = {0: 1.0, 1: 0.7, 2: 0.8, 3: 0.9, 4: 1.3, 5: 1.6, 6: 1.4}
_FERIADOS = {(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (12, 25)}


def _popular(dias: int, semente: int, a_frente: int = 0) -> None:
    """Gera o histórico. Com `a_frente` > 0 NÃO recria nada: ESTENDE um banco que já existe —
    completa o último dia e simula `a_frente` dias futuros, com timestamps futuros (ver `--a-frente`)."""
    from sqlalchemy import select

    from sistema_lanchonete.domain.enums import FormaPagamento, PerfilUsuario, TipoMovimento
    from sistema_lanchonete.domain.caixa import Caixa
    from sistema_lanchonete.domain.comanda import Comanda
    from sistema_lanchonete.domain.quitacao_consumo import QuitacaoConsumo
    from sistema_lanchonete.repository.unit_of_work import UnitOfWork
    from sistema_lanchonete.services.auth_service import AuthService
    from sistema_lanchonete.services.caixa_service import CaixaService
    from sistema_lanchonete.services.comanda_service import ComandaService
    from sistema_lanchonete.services.funcionario_service import FuncionarioService
    from sistema_lanchonete.services.pagamento_service import PagamentoService

    rng = random.Random(semente)
    agora = datetime.now().replace(microsecond=0)
    hoje = agora.date()

    with UnitOfWork() as uow:
        auth = AuthService(uow)
        gerente = next(u for u in uow.usuarios.listar_ativos() if u.perfil is PerfilUsuario.GERENTE)
        auth.login_como(gerente.id, PIN)
        funcionarios = FuncionarioService(uow, auth)
        comandas = ComandaService(uow, auth)
        pagamentos = PagamentoService(uow, auth, comandas, funcionarios)
        caixas = CaixaService(uow, auth)

        # --- a equipe: cada um com um ritmo, para a tendência ter o que mostrar
        equipe = {
            "Ana Souza": {"entrou_ha": dias, "presenca": 0.90, "ritmo": "sobe"},
            "Bruno Lima": {"entrou_ha": dias, "presenca": 0.75, "ritmo": "cai"},
            "Carla Dias": {"entrou_ha": 20, "presenca": 0.80, "ritmo": "estavel"},  # sem tempo de casa ainda
        }
        garcons = {}
        if a_frente:  # estender: a equipe já existe
            garcons = {f.nome: f for f in uow.funcionarios.listar_todos() if f.nome in equipe}
            consumidores = []
        else:
            for nome in equipe:
                garcons[nome] = funcionarios.criar(nome, "Garçom")
            consumidores = [funcionarios.criar("Davi Rocha", "Cozinha"), funcionarios.criar("Elisa Prado", "Cozinha")]

        # --- cardápio com popularidade e custo: alguns produtos sem custo, de propósito
        produtos = [p for p in uow.produtos.listar_para_lancamento() if not p.is_combo and p.preco > 0]
        rng.shuffle(produtos)
        pesos = [1 / (i + 1) ** 0.8 for i in range(len(produtos))]
        for i, p in enumerate(produtos):
            if a_frente or p.custo is not None:  # custo real (cardápio importado) ou banco já povoado: não se sobrescreve
                continue
            p.custo = None if i % 9 == 8 else dinheiro(Decimal(p.preco) * Decimal(str(rng.uniform(0.25, 0.65))))
        uow.commit()
        mesas = uow.mesas.listar_todos()[:20]

        # ------------------------------------------------------------------
        def hora_da_venda(dia):
            h = min(23.6, max(17.7, rng.gauss(20.6, 1.2)))
            return datetime.combine(dia, time(int(h), int((h % 1) * 60), rng.randint(0, 59)))

        def total_a_pagar(comanda) -> Decimal:
            return comandas.calcular_total_a_pagar(comanda.id)

        def pagar(comanda, consumidor=None) -> None:
            total = total_a_pagar(comanda)
            if consumidor is not None:
                pagamentos.registrar(
                    comanda.id, FormaPagamento.CONSUMO_INTERNO, total,
                    funcionario_consumo_id=consumidor.id, traco_assinatura=ASSINATURA,
                )
                return
            sorteio = rng.random()
            if sorteio < 0.20 and total >= Decimal("20"):  # conta dividida: Pix e o resto em dinheiro
                metade = dinheiro(total / 2)
                pagamentos.registrar(comanda.id, FormaPagamento.PIX, metade)
                resto = total - metade
                pagamentos.registrar(comanda.id, FormaPagamento.DINHEIRO, Decimal(math.ceil(resto / 5) * 5))
            elif sorteio < 0.55:  # dinheiro, quase sempre com troco
                pagamentos.registrar(comanda.id, FormaPagamento.DINHEIRO, Decimal(math.ceil(total / 5) * 5))
            else:
                forma = rng.choices(
                    [FormaPagamento.PIX, FormaPagamento.CREDITO, FormaPagamento.DEBITO], [0.55, 0.28, 0.17]
                )[0]
                pagamentos.registrar(comanda.id, forma, total)

        def datar(comanda, abertura, fechamento, cancelada=False) -> None:
            comanda.aberta_em = abertura
            if cancelada:
                comanda.cancelada_em = fechamento
            else:
                comanda.fechada_em = fechamento
            for item in comanda.itens:
                item.lancado_em = abertura + timedelta(minutes=rng.randint(0, 6))
                if item.cancelado:
                    item.cancelado_em = item.lancado_em + timedelta(minutes=2)
            for pg in comanda.pagamentos:
                pg.registrado_em = fechamento
            uow.commit()

        def vender(dia, atendente, consumidor=None, ate=None) -> None:
            abertura = hora_da_venda(dia) if ate is None else ate - timedelta(minutes=rng.randint(20, 240))
            fechamento = abertura + timedelta(minutes=rng.randint(15, 55))
            if consumidor is None and rng.random() < 0.7:
                comanda = comandas.abrir_por_mesa(rng.choice(mesas).id)
            else:
                comanda = comandas.abrir_balcao()
            comanda.atendente_id = None if atendente is None else atendente.id
            uow.commit()

            progresso = min(1.0, (dias - (hoje - dia).days) / dias)
            ritmo = equipe[atendente.nome]["ritmo"] if atendente is not None else "estavel"
            extra = {"sobe": 0.15 + 0.45 * progresso, "cai": 0.50 * (1 - progresso), "estavel": 0.25}[ritmo]
            quantos = rng.randint(1, 2 if consumidor else 3) + (1 if rng.random() < extra else 0)
            itens = [
                comandas.lancar_item(comanda.id, p.id, rng.choices([1, 2, 3], [0.7, 0.22, 0.08])[0])
                for p in rng.choices(produtos, pesos, k=quantos)
            ]

            if consumidor is None and rng.random() < 0.04:  # venda cancelada
                comandas.cancelar(comanda.id, rng.choice(["Cliente desistiu", "Pedido em duplicidade"]), PIN)
                datar(comanda, abertura, fechamento, cancelada=True)
                return
            if consumidor is None and len(itens) > 1 and rng.random() < 0.05:  # item cancelado
                comandas.cancelar_item(itens[-1].id, "Pedido errado", PIN)
            comandas.fechar_para_conferencia(comanda.id)
            pagar(comanda, consumidor)
            datar(comanda, abertura, fechamento)

        def fechar_caixa(caixa, dia, agora_do_dia) -> None:
            resumo = caixas.resumo(caixa.id)
            esperado, maquininha = resumo.saldo_esperado, resumo.total_maquininha
            sorteio = rng.random()
            dif = Decimal("0")
            if sorteio < 0.15:
                dif = -dinheiro(rng.uniform(5, 30))
            elif sorteio < 0.25:
                dif = dinheiro(rng.uniform(2, 20))
            fechado = caixas.fechar(
                caixa.id, max(Decimal("0"), esperado + dif), maquininha,
                observacao="Faltou troco no fim da noite" if dif < 0 else None,
            )
            fechado.fechado_em = agora_do_dia

        def abrir_caixa(abertura) -> object:
            caixa = caixas.abrir(Decimal("100.00"))
            caixa.aberto_em = abertura
            caixa.numero_sequencial_dia = 1
            uow.commit()
            return caixa

        def movimentos(caixa, dia) -> None:
            """Despesa e sangria SÓ do dinheiro que há na gaveta: o PDV recusa contar um valor negativo."""
            disponivel = lambda: caixas.resumo(caixa.id).saldo_esperado  # noqa: E731
            if rng.random() < 0.45 and disponivel() > Decimal("60"):
                valor = min(dinheiro(rng.uniform(20, 80)), disponivel() - Decimal("30"))
                m = caixas.registrar_movimento(TipoMovimento.DESPESA, valor, rng.choice(["Gelo", "Gás", "Guardanapos"]))
                m.registrado_em = datetime.combine(dia, time(18, rng.randint(0, 59)))
            if rng.random() < 0.35 and disponivel() > Decimal("150"):
                valor = min(dinheiro(rng.uniform(100, 250)), disponivel() - Decimal("50"))
                m = caixas.registrar_movimento(TipoMovimento.SANGRIA, valor, "Sangria da noite")
                m.registrado_em = datetime.combine(dia, time(22, rng.randint(0, 59)))
            uow.commit()

        # ------------------------------------------------------------------
        # os dias fechados
        def dia_cheio(dia, atras, caixa=None, ja_vendeu=0, com_consumo=True) -> None:
            """Um dia inteiro: abre o caixa (ou usa o que já está aberto), vende, movimenta e fecha às 23:55."""
            presentes = [
                garcons[n] for n, e in equipe.items() if atras <= e["entrou_ha"] and rng.random() < e["presenca"]
            ] or [garcons["Ana Souza"]]
            if caixa is None:
                caixa = abrir_caixa(datetime.combine(dia, time(17, 30)))
            # Quem atende acompanha o ritmo de cada um (a Ana vai pegando mais mesas, o Bruno
            # menos), senão o sorteio sozinho esconde a tendência que o teste quer mostrar.
            progresso = min(1.0, (dias - atras) / dias)
            peso = {"sobe": 0.6 + 1.6 * progresso, "cai": 1.8 - 1.4 * progresso, "estavel": 1.0}
            pesos_do_dia = [peso[equipe[g.nome]["ritmo"]] for g in presentes]
            # o movimento tem forma: sexta/sábado/domingo vendem mais, feriado dispara,
            # e há uma tendência leve de crescimento; é o que a previsão do app precisa achar.
            fator = _FATOR_SEMANAL[dia.weekday()] * (1.0 + 0.35 * progresso)
            if (dia.month, dia.day) in _FERIADOS:
                fator *= 1.6
            base = rng.randint(8, 18)
            for _ in range(max(3, round(base * fator)) - ja_vendeu):
                vender(dia, rng.choices(presentes, pesos_do_dia)[0])
            if com_consumo:
                for _ in range(rng.choice([0, 0, 1, 1, 2])):
                    vender(dia, None, consumidor=rng.choice(consumidores))
            movimentos(caixa, dia)
            fechar_caixa(caixa, dia, datetime.combine(dia, time(23, 55)))
            uow.commit()

        if a_frente:
            # ESTENDER. O último dia do banco está incompleto (o gerador parou "agora"): completa e fecha.
            aberto = uow.caixas.buscar_aberto()
            ultimo = max(c.aberto_em.date() for c in uow.session.scalars(select(Caixa)))
            if aberto is not None:
                vendidas = len([c for c in uow.session.scalars(select(Comanda)) if c.fechada_em and c.fechada_em.date() == ultimo])
                dia_cheio(ultimo, (hoje - ultimo).days, caixa=aberto, ja_vendeu=vendidas, com_consumo=False)
            # Os dias FUTUROS, sem consumo de funcionário: o consumo em aberto soma tudo, e vazaria o futuro.
            # Nenhum caixa fica aberto: cada dia nasce e fecha com timestamp do próprio dia, e ENTRA nas
            # métricas quando a data chega (as métricas só olham até hoje).
            alvo = hoje + timedelta(days=a_frente)
            dia = max(ultimo, hoje - timedelta(days=1)) + timedelta(days=1)
            while dia <= alvo:
                if dia.weekday() != 0:  # segunda: a loja fecha
                    dia_cheio(dia, (hoje - dia).days, com_consumo=False)
                dia += timedelta(days=1)
            return

        for atras in range(dias, 0, -1):
            dia = hoje - timedelta(days=atras)
            if dia.weekday() == 0:  # segunda: a loja fecha
                continue
            dia_cheio(dia, atras)

        # o dia de hoje: um caixa ABERTO, com algumas vendas até agora
        abrir_caixa(agora - timedelta(hours=4))
        for _ in range(6):
            vender(hoje, rng.choice(list(garcons.values())), ate=agora)
        uow.commit()

        # parte do consumo já foi quitada pelo PDV; o resto fica em aberto
        for c in consumidores:
            saldo = pagamentos.calcular_saldo_devedor(c.id)
            if saldo > Decimal("10"):
                pagamentos.quitar(c.id, dinheiro(saldo * Decimal("0.4")), PIN)
        for quitacao in uow.session.scalars(select(QuitacaoConsumo)):
            quitacao.quitado_em = agora - timedelta(days=12)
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
        print(f"  funcionários    : {len(uow.funcionarios.listar_todos())}")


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
    tend = next((d for (_, i), d in docs.items() if i == "tendencias"), None)
    if tend:
        for p in tend["pessoas"]:
            print(f"  tendência de {p['nome']}: {p['situacao']} {p.get('direcao') or p.get('motivo') or ''} ({p['dias_de_casa']} dias de casa)")
    consumo = next((d for (_, i), d in docs.items() if i == "em_aberto"), None)
    if consumo:
        print(f"  consumo em aberto: R$ {consumo['total_em_aberto']} em {len(consumo['funcionarios'])} funcionário(s)")


def _escrever_nuvem_json(pasta: Path) -> None:
    destino = pasta / "nuvem" / "nuvem.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        print(f"  {destino} já existe: deixei como está.")
        return
    destino.write_text(
        json.dumps(
            {
                "projeto_id": "projeto-turing",
                "restaurante_id": "dev",
                "credencial": "credencial.json",
                "quitacao_remota": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"  escrevi {destino} (restaurante 'dev'). Falta só colocar a credencial.json na mesma pasta.")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pasta", type=Path, default=PASTA_DE_TESTE)
    p.add_argument("--dias", type=int, default=60, help="quantos dias de histórico (padrão 60)")
    p.add_argument("--semente", type=int, default=7, help="muda os números sorteados")
    p.add_argument("--recriar", action="store_true", help="apaga o banco de TESTE e refaz")
    p.add_argument("--cardapio-real", action="store_true", help="usa o cardápio REAL do banco de trabalho (só leitura), com as fotos")
    p.add_argument("--a-frente", type=int, default=0, metavar="N", help="ESTENDE o banco que já existe: completa o último dia e simula N dias futuros (entram nas métricas quando a data chega)")
    p.add_argument("--nuvem", action="store_true", help="escreve o nuvem.json de teste (restaurante dev)")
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
    if a.cardapio_real:
        if _ja_tem_vendas():
            raise SystemExit("--cardapio-real só vale num banco SEM vendas: use junto com --recriar.")
        _importar_cardapio_real(pasta)
    if a.a_frente:
        print(f"2/4 Estendendo o banco: completando o último dia e simulando {a.a_frente} dias à frente…")
        _popular(a.dias, a.semente, a_frente=a.a_frente)
    elif _ja_tem_vendas():
        print("O banco de teste já tem vendas. Use --recriar para refazer do zero.")
    else:
        print(f"2/4 Gerando {a.dias} dias de histórico (pode levar alguns minutos)…")
        _popular(a.dias, a.semente)
    print("3/4 O que ficou no banco de teste:")
    _relatorio()
    if a.nuvem:
        _escrever_nuvem_json(pasta)
    if not a.sem_ensaio:
        print("4/4 Ensaio do espelho (nuvem de memória, nada é enviado):")
        _ensaiar_o_espelho()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
