"""custo congelado e hora de lancamento no item vendido

Revision ID: e7c3b5a90d14
Revises: b3e9d5c17a42
Create Date: 2026-09-27 00:00:00.000000

Pedido do Vitor, olhando o escopo do app do dono (V2 Fase 4): o lucro de uma
venda passada não podia continuar mudando quando o custo do produto mudasse.

## O defeito

`itens_comanda` congelava o preço de VENDA (`preco_unit_congelado`, §3.6) e não
o custo. Qualquer relatório de lucro tinha que ler `produtos.custo` de HOJE,
então trocar o custo de um produto reescrevia retroativamente a margem de todas
as vendas dele. Com o dashboard do dono lendo o espelho da nuvem, isso seria um
faturamento estável com um lucro que se mexe sozinho — e sem nada na tela que
explicasse por quê.

A correção é a do preço, um passo atrás: o custo é copiado no LANÇAMENTO do
item, no mesmo instante em que o preço é copiado. Duas cópias tiradas no mesmo
instante é o que permite comparar as duas; ler o custo depois seria comparar o
preço de segunda com o custo de quarta.

## Por que a coluna nasce anulável, e o passado fica NULL

Não há backfill. Preencher as vendas antigas com o custo atual é exatamente o
defeito acima, só que assado de uma vez e depois indistinguível da verdade:
ninguém saberia mais quais números foram medidos e quais foram chutados.
`custo_unit_congelado IS NULL` quer dizer "nesta venda não sabíamos o custo", e
o agregado da Fase 4 tem que dizer sobre quantas vendas ele conseguiu calcular
lucro — a mesma regra de "ausência não é zero" que `nuvem/documentos.py` já
aplica à gaveta não conferida.

## `produtos.custo` passa a ser anulável — e os zeros de hoje viram NULL

Esta é a metade que o pedido não previa e a conferência do banco obrigou. A
coluna era `NOT NULL DEFAULT 0`, e os **193 produtos do cardápio real estavam
todos em zero** (conferido em 2026-09-27 no banco de trabalho, no do pendrive e
nas duas sementes). Não é um cardápio de graça: é um cardápio cujo custo nunca
foi preenchido. Com `NOT NULL DEFAULT 0` o banco não consegue dizer a diferença
entre "este item me custa zero" e "nunca preenchi", e por isso o
`margem_percentual` vinha devolvendo 100% para os 193.

Congelar esse zero seria gravar "lucro de 100%" dentro do histórico, em pedra,
justamente no dado que o app do dono vai ler. Então `custo` passa a aceitar
NULL, os zeros existentes viram NULL, e quem não tem custo informado aparece
como *não informado* em vez de como lucro total. Custo zero volta a ser
representável — basta digitá-lo — e passa a significar só o que diz.

A conversão é `custo = 0 -> NULL` sem exceção, e é segura porque nenhum produto
tinha custo preenchido. Numa base onde alguém já tivesse gravado um zero de
propósito, esta revisão o trataria como não informado; está escrito aqui porque
é a única perda possível da ida, e ela não existe em nenhum dos quatro bancos.

## Por que a nulidade exige recriar a tabela (e como)

O `ALTER TABLE` do SQLite não muda nulidade — nem na 3.50 que o `.exe` embarca.
Tirar o `NOT NULL` exige recriar `produtos`, que é a operação que o cabeçalho da
`f8d1a6c40b27` documenta como perigosa: o `DROP TABLE produtos` do meio do
caminho esbarra nas linhas de `combo_itens` e `itens_comanda` que apontam para
ela, com o `PRAGMA foreign_keys=ON` do §3.5 ligado.

A saída é parecida com a daquela revisão, mas não igual, e a diferença foi
medida: com o `commit()` que ela faz antes do `PRAGMA`, a primeira passada muda a
nulidade e NÃO estampa a revisão. Duas outras receitas foram testadas e
descartadas — o porquê de cada uma está na docstring de
`_mudar_nulidade_do_custo`, junto com a que ficou.

As duas colunas de `itens_comanda` entram por `ADD COLUMN` nativo, sem recriar
nada: as duas são anuláveis, então não há default a preencher.

## `lancado_em`

Entrou na mesma revisão, a pedido: o item guardava hora de cancelamento e de
impressão, mas não a de lançamento, então "a que hora esse produto sai mais" e
"quanto tempo entre o pedido e a cozinha receber" eram perguntas sem dado. É
anulável e sem backfill pelo mesmo motivo do custo: `aberta_em` é da comanda
inteira e chutá-la item a item inventaria um horário.

Os três passos são idempotentes (inspetor à mão, porque o SQLite não tem
`ADD COLUMN IF NOT EXISTS`): a máquina do food truck é a única cópia do banco, e
uma coluna acrescentada à mão para destravar um boot não pode derrubar o app no
arranque.
"""
from contextlib import contextmanager
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7c3b5a90d14'
down_revision: Union[str, Sequence[str], None] = 'b3e9d5c17a42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUNA_CUSTO_CONGELADO = "custo_unit_congelado"
COLUNA_LANCADO_EM = "lancado_em"


def _colunas(tabela: str) -> dict[str, dict]:
    inspetor = sa.inspect(op.get_bind())
    return {coluna["name"]: coluna for coluna in inspetor.get_columns(tabela)}


def _custo_aceita_nulo() -> bool:
    return bool(_colunas("produtos")["custo"]["nullable"])


def _limpar_sobra_do_batch() -> None:
    """Derruba `_alembic_tmp_produtos` de uma tentativa anterior interrompida.

    O `batch_alter_table` monta a tabela nova com esse nome fixo. Se a migração
    morrer no meio (e no SQLite o DDL já feito FICA, porque o pysqlite roda DDL
    em autocommit), a sobra faz a tentativa seguinte falhar com
    `table _alembic_tmp_produtos already exists` — um erro que não diz nada sobre
    a causa real e que transforma uma falha recuperável em banco travado. Medido
    em 2026-09-27, e é o mesmo motivo de todos os passos desta migração serem
    idempotentes: a máquina do food truck é a única cópia do banco.
    """
    op.execute("DROP TABLE IF EXISTS _alembic_tmp_produtos")


@contextmanager
def _sem_fks():
    """Desliga as FKs enquanto `produtos` é recriada.

    Tem que ser chamado ANTES de qualquer DML da migração — ver a docstring de
    `_mudar_nulidade_do_custo`.

    ## Por que não religa de verdade, e por que isso é seguro

    O `ON` do `finally` é uma tentativa, e em geral o SQLite a IGNORA: o
    `batch_alter_table` copia as linhas com `INSERT INTO ... SELECT`, que é DML, e
    o pysqlite abre transação para DML — dentro de transação o `PRAGMA
    foreign_keys` não muda. Não há como fechar essa transação aqui sem o
    `conexao.commit()` que desarruma a estampa da revisão (medido; ver
    `_mudar_nulidade_do_custo`). Uma versão anterior desta função ERRAVA por
    exigir que o `ON` pegasse: ela derrubava uma migração que estava correta e
    deixava `_alembic_tmp_produtos` para trás.

    Então o que é conferido é a propriedade que importa, e não o estado do
    pragma: `PRAGMA foreign_key_check`, que varre o banco inteiro e não depende
    de as FKs estarem ligadas. Se a recriação tivesse deixado um filho apontando
    para o vazio, ele aparece aqui e a migração falha.

    As FKs seguem desligadas nesta CONEXÃO até o fim do comando do Alembic. Isso
    não vaza para o app: `repository/base.py` liga `PRAGMA foreign_keys=ON` em
    toda conexão nova (§3.5), e o processo que roda a migração não é o que atende
    o balcão. E o que ainda roda nesta conexão depois daqui é um `UPDATE` em
    `produtos.custo`, que não cria nem desfaz vínculo nenhum.
    """
    conexao = op.get_bind()
    conexao.exec_driver_sql("PRAGMA foreign_keys=OFF")
    if conexao.exec_driver_sql("PRAGMA foreign_keys").scalar():
        # Transação já aberta: o PRAGMA foi engolido e o `DROP TABLE` morreria
        # uns comandos adiante com uma mensagem que não explica a causa.
        raise RuntimeError(
            "Não foi possível desligar as FKs: há transação aberta. O "
            "`_sem_fks()` precisa vir antes de qualquer DML desta migração."
        )
    try:
        yield
    finally:
        conexao.exec_driver_sql("PRAGMA foreign_keys=ON")
        orfaos = conexao.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
        if orfaos:
            raise RuntimeError(
                f"A recriação de `produtos` deixou vínculos órfãos: {orfaos[:5]}"
            )


def _mudar_nulidade_do_custo(*, aceita_nulo: bool) -> None:
    """Recria `produtos` só para trocar o `NOT NULL` de `custo`.

    Recriar é obrigatório: o `ALTER TABLE` do SQLite não muda nulidade em versão
    nenhuma, nem na 3.50 que o `.exe` embarca. E recriar `produtos` é a operação
    que o cabeçalho da `f8d1a6c40b27` documenta como perigosa — o `DROP TABLE`
    que o `batch_alter_table` faz no meio esbarra nas linhas de `combo_itens` e
    `itens_comanda` que apontam para ela, com o `PRAGMA foreign_keys=ON` do §3.5
    ligado.

    ## Duas receitas que foram medidas e descartadas, em 2026-09-27

    `PRAGMA defer_foreign_keys=ON` **não funciona aqui**, e era a candidata mais
    limpa: ela vale dentro de uma transação e se desliga sozinha no commit. Mas o
    pysqlite roda DDL em AUTOCOMMIT — não abre transação para `ALTER`/`DROP`/
    `CREATE` —, então cada comando do `batch_alter_table` confirma e desliga o
    `defer` antes do `DROP TABLE`. Medido: `FOREIGN KEY constraint failed` no
    `DROP TABLE produtos`.

    `foreign_keys=OFF` precedido de `conexao.commit()`, que é a receita de
    `f8d1a6c40b27._dropar_coluna`, funciona para o DDL mas atrapalha a
    escrituração do Alembic: na primeira passada a nulidade mudava e a revisão
    NÃO era estampada, deixando o banco com as colunas novas e a revisão antiga
    (uma segunda passada, pelos guardas idempotentes, completava). O `commit()`
    está de fora por isso, e é seguro: sem transação aberta, o `PRAGMA` vale na
    hora — era só do `commit()` que ele precisava lá, e lá aquele galho só roda
    em SQLite antigo, que na prática nunca é exercitado.

    Fica então `foreign_keys=OFF` puro, religado no `finally` porque um banco que
    seguisse com as FKs desligadas passaria a aceitar item órfão em silêncio, que
    é exatamente o que o §3.5 existe para impedir.

    ## Quem desliga as FKs é o chamador, e antes de qualquer DML

    Este `PRAGMA` **não** mora aqui dentro, e a razão foi medida no `downgrade`:
    lá o `UPDATE` dos custos vem antes da troca de nulidade (o dado tem que caber
    no `NOT NULL` antes de ele voltar), o `UPDATE` é DML, o pysqlite abre
    transação para DML — e dentro de uma transação o `PRAGMA foreign_keys` é
    **ignorado em silêncio**. O `DROP TABLE produtos` então morria com
    `FOREIGN KEY constraint failed` enquanto o `upgrade`, cuja ordem é inversa,
    passava limpo.

    O que salva é uma assimetria do SQLite: o `PRAGMA` não pode ser ALTERADO
    dentro de uma transação, mas um valor definido ANTES dela continua valendo.
    Por isso `_sem_fks()` embrulha a função inteira, do lado de fora e antes de a
    primeira linha de DML rodar.
    """
    with op.batch_alter_table("produtos", schema=None) as batch_op:
        batch_op.alter_column(
            "custo",
            existing_type=sa.Numeric(10, 2),
            nullable=aceita_nulo,
            existing_server_default=None,
        )

    conexao = op.get_bind()

    # A varredura por órfãos mora no `_sem_fks()`, que embrulha esta função.
    #
    # Aqui fica a outra metade, que ela NÃO cobre: uma FK que
    # a recriação tivesse deixado de redeclarar não pode ser violada, então
    # passaria limpa. Por isso a declaração é conferida separadamente — se a
    # `produtos` recriada perdesse o vínculo com `categorias`, um produto poderia
    # nascer numa categoria inexistente e ficar fora de toda tela do Cardápio,
    # que entra pela categoria.
    fks = {linha[2] for linha in conexao.exec_driver_sql("PRAGMA foreign_key_list(produtos)")}
    if "categorias" not in fks:
        raise RuntimeError(
            "A recriação de `produtos` perdeu a chave estrangeira para "
            f"`categorias` (restaram: {sorted(fks)})."
        )


def upgrade() -> None:
    """Upgrade schema."""
    _limpar_sobra_do_batch()
    itens = _colunas("itens_comanda")

    if COLUNA_CUSTO_CONGELADO not in itens:
        # Anulável e sem `server_default`: NULL aqui é informação (não sabíamos
        # o custo desta venda), e um default de 0 diria "custou zero" sobre
        # todo item lançado antes desta revisão.
        op.add_column(
            "itens_comanda",
            sa.Column(COLUNA_CUSTO_CONGELADO, sa.Numeric(10, 2), nullable=True),
        )

    if COLUNA_LANCADO_EM not in itens:
        op.add_column(
            "itens_comanda",
            sa.Column(COLUNA_LANCADO_EM, sa.DateTime(), nullable=True),
        )

    if not _custo_aceita_nulo():
        with _sem_fks():
            _mudar_nulidade_do_custo(aceita_nulo=True)

    # A conversão que dá sentido à coluna anulável. Depois da troca de nulidade,
    # nunca antes: com `NOT NULL` ainda de pé este UPDATE morreria em todas as
    # linhas. E fora do `_sem_fks()`, porque é DML e abriria a transação que
    # impediria o `PRAGMA` de voltar.
    op.execute("UPDATE produtos SET custo = NULL WHERE custo = 0")


def downgrade() -> None:
    """Downgrade schema."""
    _limpar_sobra_do_batch()
    # Antes de devolver o `NOT NULL`, o dado tem que caber nele. A volta é a ida
    # ao contrário e perde a distinção que a ida criou: "custo não informado"
    # vira zero outra vez, e com ele a margem de 100% na tela do Cardápio. É o
    # estado anterior a esta revisão, e é o preço de poder despromover a versão
    # com o food truck aberto.
    #
    # O `_sem_fks()` abre AQUI, antes do `UPDATE`, e não em volta só da troca de
    # nulidade: o `UPDATE` é DML, abre transação, e dentro de transação o
    # `PRAGMA foreign_keys` é ignorado em silêncio — era exatamente assim que o
    # `downgrade` morria no `DROP TABLE produtos` enquanto o `upgrade`, de ordem
    # inversa, passava. Ver `_mudar_nulidade_do_custo`.
    with _sem_fks():
        op.execute("UPDATE produtos SET custo = 0 WHERE custo IS NULL")

        if _custo_aceita_nulo():
            _mudar_nulidade_do_custo(aceita_nulo=False)

    # `DROP COLUMN` nativo (SQLite 3.35+; o `.exe` embarca a 3.50) e não
    # `batch_alter_table`, pelo motivo do cabeçalho da `f8d1a6c40b27`: nativo a
    # coluna sai sem recriar `itens_comanda` nem tocar as FKs de quem aponta
    # para ela. Voltar perde o custo e a hora já congelados, e não há para onde
    # movê-los.
    itens = _colunas("itens_comanda")
    if COLUNA_LANCADO_EM in itens:
        op.execute(f"ALTER TABLE itens_comanda DROP COLUMN {COLUNA_LANCADO_EM}")
    if COLUNA_CUSTO_CONGELADO in itens:
        op.execute(f"ALTER TABLE itens_comanda DROP COLUMN {COLUNA_CUSTO_CONGELADO}")
