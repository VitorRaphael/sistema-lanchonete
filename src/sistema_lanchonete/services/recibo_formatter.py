"""O layout do cupom do cliente — recibo e pré-conta — em colunas (§9.30).

Antes, recibo e pré-conta montavam cada um o próprio cabeçalho, a lista
"2x X-Burger ....... 46,00" e o rodapé, dentro do `impressao_service`. Os dois
são o MESMO cupom com um miolo diferente (a pré-conta mostra o subtotal;
o recibo, os pagamentos), e este módulo é a parte comum:

* **cabeçalho** — nome da loja em destaque, cidade/UF, número da comanda e
  data/hora (o telefone da loja saiu de toda notinha em 2026-11-26);
* **tabela de itens** — `DESCRIÇÃO | PREÇO | QTD | TOTAL` entre tracejados,
  com as colunas numéricas encostadas na direita. O mesmo produto lançado em
  rodadas diferentes sai numa linha só (`agrupar_itens`). Não há coluna de
  código (o id do produto não diz nada ao cliente e tomava 8 letras da
  descrição) nem observação ("sem maionese" é recado para a cozinha, que já
  saiu no cupom de produção; na conta o cliente confere o que pediu e quanto
  custou);
* **total em destaque** e **rodapé** — operador, local, permanência e o aviso
  `NÃO É DOCUMENTO FISCAL`.

Tudo aqui é puro, como no `formatador_cupom`: entram dados já lidos e a data
por parâmetro, sai `Documento`. Nada abre banco nem lê o relógio, e é isso que
deixa cada largura testável com um assert. Custo: uma passada pelos itens,
algumas strings por linha — nada que o Celeron perceba.

## A escala (§9.30)

Só as linhas de DESTAQUE saem ampliadas (`BlocoTexto(ampliado=True)`): o nome
da loja e o TOTAL. A tabela fica na fonte normal, porque em 3x uma bobina de 48
colunas só teria 16 e cinco colunas não cabem em 16. Quem sabe a escala é a
impressora (`Impressora.escala_fonte`); este módulo só precisa dela para
QUEBRAR a linha ampliada na largura que ela vai ter no papel.

## A tabela em duas larguras

Com 40 colunas ou mais, uma linha por item com as cinco colunas lado a lado.
Abaixo disso (a bobina de 58mm, 32 colunas), a descrição ficaria curta
demais; aí cada item vira DUAS linhas — a descrição em cima, preço,
quantidade e total embaixo, nas mesmas colunas do cabeçalho. As colunas
continuam alinhadas, só empilhadas.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from fractions import Fraction

from sistema_lanchonete.hardware.impressora_escpos import BlocoTexto, Documento
from sistema_lanchonete.services import formatador_cupom as cupom
from sistema_lanchonete.services.dinheiro import dinheiro

AVISO_FISCAL = "NÃO É DOCUMENTO FISCAL"

# Abaixo disto a descrição, numa linha só com as outras quatro colunas, fica
# curta demais para ler um nome de produto — e a tabela passa a empilhar.
LARGURA_MINIMA_DA_DESCRICAO = 12

# Largura do relatório em papel largo (impressora de 80 colunas). Nela o cupom
# usa o layout FIXO abaixo, em vez das colunas calculadas pelos dados.
LARGURA_RELATORIO = 80
COL_PRECO = 10
COL_QTD = 6
COL_TOTAL = 14

# Do 48 colunas (bobina de 80mm, fonte normal) para cima o cupom usa o layout
# do relatório — réguas "=", cabeçalho centralizado, PEDIDO/DATA na mesma
# linha, TOTAL pontilhado. Abaixo disso (58mm) a descrição não teria espaço.
LARGURA_MINIMA_RELATORIO = 48

ROTULO_PRECO_UNIT = "PREÇO UNIT"
ROTULO_DESCRICAO = "DESCRIÇÃO"
ROTULO_PRECO = "PREÇO"
ROTULO_QTD = "QTD"
ROTULO_TOTAL = "TOTAL"


@dataclass(frozen=True, slots=True)
class DadosDaLoja:
    """O que a loja cadastrou em Configurações. Campo vazio não imprime linha."""

    nome: str | None = None
    cidade: str | None = None
    uf: str | None = None

    @classmethod
    def de(cls, config: object | None) -> "DadosDaLoja":
        """Lido da `LojaConfig` (ou de nada: banco sem a linha única ainda)."""
        if config is None:
            return cls()
        return cls(
            getattr(config, "nome_loja", None),
            getattr(config, "cidade", None),
            getattr(config, "uf", None),
        )

    def cidade_uf(self) -> str:
        cidade = " ".join((self.cidade or "").split())
        uf = (self.uf or "").strip().upper()
        if cidade and uf:
            return f"{cidade}/{uf}"
        return cidade or uf


@dataclass(frozen=True, slots=True)
class ItemDoRecibo:
    """Uma linha da tabela, já sem vínculo com o SQLAlchemy.

    `codigo` é o id do produto. Não sai no papel: é a chave que junta as
    rodadas do mesmo produto em `agrupar_itens`. `observacao` também não sai
    no cupom do cliente (é recado de produção); fica no tipo porque é o dado
    do item, lido junto com o resto.
    """

    codigo: int
    descricao: str
    preco_unitario: Decimal
    quantidade: int
    observacao: str | None = None

    @property
    def total(self) -> Decimal:
        return dinheiro(dinheiro(self.preco_unitario) * self.quantidade)


def agrupar_itens(itens: Sequence[ItemDoRecibo]) -> list[ItemDoRecibo]:
    """Junta numa linha o mesmo produto lançado em rodadas diferentes.

    Três "Artesanal De Picles" pedidos em duas vezes saem como uma linha de
    QTD 3, e não como duas linhas soltas que o cliente precisa somar de cabeça.

    A chave é `(produto, preço)`:

    * o **produto** pelo id, e não pelo nome — dois produtos com o mesmo nome
      cadastrado não se fundem (mesma regra de `agrupar_itens_producao`);
    * o **preço** congelado entra porque o cardápio pode mudar de preço entre
      uma rodada e outra, e uma linha só mostraria um preço unitário que não
      fecha com o total.

    A **observação** NÃO entra, ao contrário do cupom de produção: ela não sai
    na conta, e "X-Burger sem cebola" + "X-Burger com cebola" virariam duas
    linhas idênticas no papel. O item agrupado sai sem observação.

    A ordem é a da primeira aparição de cada chave: a conta segue a ordem em
    que os itens foram lançados.
    """
    grupos: dict[tuple[int, Decimal], ItemDoRecibo] = {}
    for item in itens:
        chave = (item.codigo, dinheiro(item.preco_unitario))
        anterior = grupos.get(chave)
        quantidade = item.quantidade + (anterior.quantidade if anterior else 0)
        base = anterior or item
        grupos[chave] = ItemDoRecibo(base.codigo, base.descricao, base.preco_unitario, quantidade)
    return list(grupos.values())


@dataclass(frozen=True, slots=True)
class _Colunas:
    """As larguras de uma tabela, calculadas uma vez para todos os itens."""

    descricao: int
    preco: int
    qtd: int
    total: int
    empilhada: bool


def cortar(texto: str, largura: int) -> str:
    """Corta o que passar de `largura`. Nenhuma coluna estoura."""
    return str(texto)[: max(int(largura), 0)]


def pad_end(texto: str, largura: int) -> str:
    """Alinha à esquerda: corta em `largura` e completa com espaços à direita."""
    return cortar(texto, largura).ljust(largura)


def pad_start(texto: str, largura: int) -> str:
    """Alinha à direita: corta em `largura` e completa com espaços à esquerda."""
    return cortar(texto, largura).rjust(largura)


def centralizado(texto: str, largura: int = LARGURA_RELATORIO) -> str:
    """Texto centralizado, preenchido até `largura` (a linha sai com a largura exata)."""
    return cortar(texto, largura).center(largura)


def linha_pontilhada(
    rotulo: str, valor: str, largura: int = LARGURA_RELATORIO, margem: int = 2
) -> str:
    """'TOTAL . . . . . R$ 23,00': pontos alternados com espaço entre rótulo e valor.

    `margem` é o vão em branco antes do valor. A linha sai com `largura` exata.
    """
    valor_txt = f"{' ' * margem}{valor}"
    vao = max(largura - len(rotulo) - len(valor_txt), 0)
    return cortar(f"{rotulo}{(' .' * vao)[:vao]}{valor_txt}", largura).ljust(largura)


def largura_ampliada(largura: int, escala: "int | Fraction") -> int:
    """Quantos caracteres cabem numa linha ampliada: a largura dividida pela escala.

    `escala` pode ser fracionária: com o corpo do cupom já ampliado, o destaque
    é MAIOR que o corpo só na razão destaque/corpo (3x sobre 2x = 3/2), e
    `largura` é a do corpo.
    """
    return max(int(Fraction(int(largura)) / max(Fraction(escala), 1)), 1)


def permanencia(inicio: datetime | None, fim: datetime) -> str | None:
    """'45min' ou '1h 05min'. `None` sem início, ou com o relógio andando para trás."""
    if inicio is None or fim < inicio:
        return None
    minutos = int((fim - inicio).total_seconds() // 60)
    horas, resto = divmod(minutos, 60)
    return f"{horas}h {resto:02d}min" if horas else f"{resto}min"


# ---------------------------------------------------------------------------
# Cabeçalho
# ---------------------------------------------------------------------------


def cabecalho(
    loja: DadosDaLoja,
    titulo: str,
    numero_comanda: int,
    agora: datetime,
    largura: int,
    escala: int,
    subtitulo: str | None = None,
) -> Documento:
    """Loja, contato, tipo do cupom, número da comanda e data/hora.

    `subtitulo` é o título do relatório ("RELATÓRIO DE CONSUMO", §9.32),
    centralizado abaixo do tipo do cupom. Opcional porque a pré-conta e o
    recibo não são o mesmo documento, e nem todo cupom quer essa linha.

    O nome da loja é a linha ampliada. Loja sem nome cadastrado não imprime
    "SEM NOME": quem sobe para o destaque é o título do cupom (RECIBO).
    """
    if largura >= LARGURA_MINIMA_RELATORIO:
        return _cabecalho_80(loja, titulo, numero_comanda, agora, subtitulo, largura, escala)
    documento: Documento = []
    nome = " ".join((loja.nome or "").split())
    destaque = nome.upper() if nome else titulo
    for linha in cupom.quebrar(destaque, largura_ampliada(largura, escala)):
        documento.append(BlocoTexto(linha, negrito=True, centralizado=True, ampliado=True))
    if loja.cidade_uf():
        for linha in cupom.quebrar(loja.cidade_uf(), largura):
            documento.append(BlocoTexto(linha, centralizado=True))
    if nome:
        documento.append(BlocoTexto(titulo, negrito=True, centralizado=True))
    if subtitulo:
        for linha in cupom.quebrar(subtitulo, largura):
            documento.append(BlocoTexto(linha, negrito=True, centralizado=True))
    documento.append(BlocoTexto(cupom.separador(largura)))
    documento.append(
        BlocoTexto(
            cupom.duas_colunas(f"COMANDA Nº {numero_comanda}", cupom.data_hora(agora), largura),
            negrito=True,
        )
    )
    return documento


# ---------------------------------------------------------------------------
# Tabela de itens
# ---------------------------------------------------------------------------


def _colunas(itens: Sequence[ItemDoRecibo], largura: int) -> _Colunas:
    """As larguras vêm dos DADOS, não de um número fixo: um total de R$ 1.234,56
    alarga a coluna TOTAL para todos, e nenhum valor é cortado."""
    preco = max([len(ROTULO_PRECO), *(len(cupom.moeda(i.preco_unitario)) for i in itens)])
    qtd = max([len(ROTULO_QTD), *(len(str(i.quantidade)) for i in itens)])
    total = max([len(ROTULO_TOTAL), *(len(cupom.moeda(i.total)) for i in itens)])

    # Linha única: descrição e três números, com um espaço entre cada.
    numeros = preco + 1 + qtd + 1 + total
    descricao = largura - 1 - numeros
    if descricao >= LARGURA_MINIMA_DA_DESCRICAO:
        return _Colunas(descricao, preco, qtd, total, False)
    # Empilhada: a descrição tem a linha de cima inteira.
    return _Colunas(max(largura, 1), preco, qtd, total, True)


def _numeros(preco: str, qtd: str, total: str, c: _Colunas) -> str:
    return f"{preco.rjust(c.preco)} {qtd.rjust(c.qtd)} {total.rjust(c.total)}"


def tabela_de_itens(
    itens: Sequence[ItemDoRecibo], largura: int, largura_itens: int | None = None
) -> Documento:
    """Cabeçalho de colunas e uma (ou duas) linhas por item, entre tracejados.

    Os itens repetidos são agrupados aqui (`agrupar_itens`), para que nenhum
    cupom do cliente — pré-conta ou recibo — saia com o mesmo produto em duas
    linhas.

    `largura_itens` (2026-11-26) é a largura da FONTE CHEIA da impressora
    (`colunas_da_fonte_cheia`), menor que `largura` quando o cupom está na
    condensada: 48 contra 64 na bobina de 80mm. Com ela, o cabeçalho das
    colunas e os itens saem na fonte cheia (`BlocoTexto.fonte_cheia`), maiores,
    ocupando a mesma largura de papel; os tracejados seguem na condensada, de
    ponta a ponta. É o pedido do Vitor: itens e valores grandes, e o resto da
    nota pequeno para ela não crescer.
    """
    if largura_itens is not None and 0 < largura_itens < largura:
        return [
            BlocoTexto("-" * largura)
            if bloco.texto and set(bloco.texto) == {"-"}
            else replace(bloco, fonte_cheia=True)
            for bloco in tabela_de_itens(itens, largura_itens)
        ]
    itens = agrupar_itens(itens)
    if largura >= LARGURA_MINIMA_RELATORIO:
        return _tabela_80(itens, largura)
    c = _colunas(itens, largura)
    documento: Documento = [BlocoTexto(cupom.separador(largura))]

    if c.empilhada:
        documento.append(BlocoTexto(ROTULO_DESCRICAO[:largura], negrito=True))
        documento.append(
            BlocoTexto(
                _numeros(ROTULO_PRECO, ROTULO_QTD, ROTULO_TOTAL, c).rjust(largura), negrito=True
            )
        )
    else:
        documento.append(
            BlocoTexto(
                f"{ROTULO_DESCRICAO.ljust(c.descricao)[: c.descricao]} "
                + _numeros(ROTULO_PRECO, ROTULO_QTD, ROTULO_TOTAL, c),
                negrito=True,
            )
        )
    documento.append(BlocoTexto(cupom.separador(largura)))

    for item in itens:
        descricao = cupom.quebrar(item.descricao, c.descricao) or [""]
        numeros = _numeros(
            cupom.moeda(item.preco_unitario), str(item.quantidade), cupom.moeda(item.total), c
        )
        if c.empilhada:
            documento.extend(BlocoTexto(linha) for linha in descricao)
            documento.append(BlocoTexto(numeros.rjust(largura)))
        else:
            documento.append(BlocoTexto(f"{descricao[0].ljust(c.descricao)} {numeros}"))
            documento.extend(BlocoTexto(resto) for resto in descricao[1:])

    documento.append(BlocoTexto(cupom.separador(largura)))
    return documento


# ---------------------------------------------------------------------------
# Total e rodapé
# ---------------------------------------------------------------------------


def total_em_destaque(
    rotulo: str,
    valor: Decimal,
    largura: int,
    escala: int,
    preenchimento: str = " ",
) -> Documento:
    """'TOTAL  R$ 46,00' ampliado; se não couber na largura ampliada, em duas.

    Na bobina de 58mm em 4x cabem 8 caracteres: "TOTAL" numa linha e
    "R$ 46,00" na outra. Um valor que nem assim cabe (R$ 1.234,56 em 8) sai em
    negrito no tamanho normal — cortado pela impressora, o total mentiria.
    """
    valor_texto = f"R$ {cupom.moeda(valor)}"
    if largura >= LARGURA_RELATORIO:
        # Papel largo: o total não é ampliado (40 colunas ampliadas), é a linha
        # pontilhada de 80 colunas, logo abaixo do tracejado que fecha a tabela.
        return [BlocoTexto(linha_pontilhada(rotulo, valor_texto, largura), negrito=True)]
    estreita = largura_ampliada(largura, escala)
    if len(rotulo) + 1 + len(valor_texto) <= estreita:
        # Os pontinhos (§9.32) só entram na linha que CABE inteira. Nas duas
        # linhas do fallback abaixo não há um vão entre rótulo e valor para
        # preencher — eles estão em linhas diferentes —, e uma fileira de
        # pontos sozinha seria ruído.
        return [
            BlocoTexto(
                cupom.duas_colunas(rotulo, valor_texto, estreita, preenchimento),
                negrito=True,
                ampliado=True,
            )
        ]
    documento: Documento = [
        BlocoTexto(linha, negrito=True, centralizado=True, ampliado=True)
        for linha in cupom.quebrar(rotulo, estreita)
    ]
    if len(valor_texto) <= estreita:
        documento.append(BlocoTexto(valor_texto, negrito=True, centralizado=True, ampliado=True))
    else:
        documento.append(BlocoTexto(valor_texto, negrito=True, centralizado=True))
    return documento


def rodape(
    operador: str,
    local: str,
    tempo: str | None,
    largura: int,
    despedida: str | None = None,
) -> Documento:
    """Operador, local, permanência (quando houver) e o aviso fiscal."""
    if largura >= LARGURA_MINIMA_RELATORIO:
        return _rodape_80(operador, local, tempo, despedida, largura)
    documento: Documento = [BlocoTexto(cupom.separador(largura))]
    linhas = [f"OPERADOR(A): {operador}"]
    # LOCAL e permanência dividem a linha (§9.32): são a mesma informação
    # ("onde e por quanto tempo") e juntas economizam uma linha de bobina. Se o
    # local for comprido a ponto de não sobrar vão, `duas_colunas` encurta o
    # local e preserva o tempo — mas aqui quem pode ser comprido é o nome do
    # operador, que por isso ficou na linha dele.
    for texto in linhas:
        # `funcionarios.nome` aceita 120 caracteres e a bobina pode ter 32.
        documento.extend(BlocoTexto(linha) for linha in cupom.quebrar(texto, largura))

    # A linha do local NÃO passa por `quebrar`: ela já vem montada em duas
    # colunas, e `quebrar` normaliza espaços — os espaços que alinham
    # "Permanência" na direita virariam um espaço só. `duas_colunas` já
    # respeita a largura e já encurta o local quando falta vão, então não há
    # nada a quebrar aqui.
    if tempo:
        # `duas_colunas_ou_empilhado` porque o local é texto livre: numa bobina
        # de 20 colunas "LOCAL: MESA 12" e "Permanência: 785h 28min" não cabem
        # juntos, e o par empilha em vez de estourar a largura.
        documento.extend(
            BlocoTexto(linha)
            for linha in cupom.duas_colunas_ou_empilhado(
                f"LOCAL: {local}", f"Permanência: {tempo}", largura
            )
        )
    else:
        documento.extend(
            BlocoTexto(linha) for linha in cupom.quebrar(f"LOCAL: {local}", largura)
        )
    documento.append(BlocoTexto(cupom.separador(largura)))
    for linha in cupom.quebrar(AVISO_FISCAL, largura):
        documento.append(BlocoTexto(linha, negrito=True, centralizado=True))
    if despedida:
        for linha in cupom.quebrar(despedida, largura):
            documento.append(BlocoTexto(linha, centralizado=True))
    return documento


# ---------------------------------------------------------------------------
# Layout fixo de 80 colunas
# ---------------------------------------------------------------------------


def _cabecalho_80(
    loja: DadosDaLoja,
    titulo: str,
    numero_comanda: int,
    agora: datetime,
    subtitulo: str | None,
    L: int = LARGURA_RELATORIO,
    escala: int = 1,
) -> Documento:
    """Loja e cidade/UF centralizados; data à esquerda e pedido à direita."""
    nome = " ".join((loja.nome or "").split())
    contato = loja.cidade_uf()
    documento: Documento = [BlocoTexto("=" * L)]
    if L < LARGURA_RELATORIO:
        # Abaixo de 80 colunas o "Tamanho da fonte" cadastrado vale: o nome da
        # loja sai ampliado (e o TOTAL, em `total_em_destaque`).
        for linha in cupom.quebrar((nome or titulo).upper(), largura_ampliada(L, escala)):
            documento.append(BlocoTexto(linha, negrito=True, centralizado=True, ampliado=True))
    else:
        documento.append(BlocoTexto(centralizado((nome or titulo).upper(), L), negrito=True))
    if contato:
        documento.append(BlocoTexto(centralizado(contato, L)))
    documento.append(BlocoTexto("=" * L))
    direita = f"PEDIDO: {numero_comanda:06d}"
    rotulo_data = "DATA DE IMPRESSÃO" if L - len(direita) >= 38 else "IMPRESSO"
    esquerda = f"{rotulo_data}: {agora:%d/%m/%y %H:%M:%S}"
    documento.append(BlocoTexto(esquerda + pad_start(direita, L - len(esquerda)), negrito=True))
    documento.append(BlocoTexto(centralizado(subtitulo or titulo, L), negrito=True))
    return documento


def _larguras_da_tabela(L: int) -> tuple[int, int, int, int]:
    """(descrição, preço, qtd, total) somando exatamente `L`.

    Em 80 colunas são as larguras fixas do relatório. Mais estreito, os
    números encolhem (e "PREÇO UNIT" vira "PREÇO") para a descrição ter o resto.
    """
    if L >= LARGURA_RELATORIO:
        return L - COL_PRECO - COL_QTD - COL_TOTAL, COL_PRECO, COL_QTD, COL_TOTAL
    return L - 8 - 4 - 9, 8, 4, 9


def _linha_da_tabela_80(
    descricao: str,
    preco: str,
    qtd: str,
    total: str,
    L: int = LARGURA_RELATORIO,
) -> str:
    # A soma das colunas fecha em `L`, sem folga nem estouro.
    d, p, q, t = _larguras_da_tabela(L)
    return pad_end(descricao, d) + pad_start(preco, p) + pad_start(qtd, q) + pad_start(total, t)


def _tabela_80(itens: Sequence[ItemDoRecibo], L: int = LARGURA_RELATORIO) -> Documento:
    rotulo_preco = ROTULO_PRECO_UNIT if L >= LARGURA_RELATORIO else ROTULO_PRECO
    documento: Documento = [
        BlocoTexto("-" * L),
        BlocoTexto(
            _linha_da_tabela_80(ROTULO_DESCRICAO, rotulo_preco, ROTULO_QTD, ROTULO_TOTAL, L),
            negrito=True,
        ),
        BlocoTexto("-" * L),
    ]
    largura_desc, *_ = _larguras_da_tabela(L)
    for item in itens:
        # Estreito, o nome longo quebra em mais linhas em vez de ser cortado.
        # A descrição guarda um espaço antes do preço, para os dois não colarem.
        partes = (
            cupom.quebrar(item.descricao, largura_desc - 1) or [""]
            if L < LARGURA_RELATORIO
            else [" ".join(item.descricao.split())[: largura_desc - 1]]
        )
        documento.append(
            BlocoTexto(
                _linha_da_tabela_80(
                    partes[0],
                    cupom.moeda(item.preco_unitario),
                    f"{item.quantidade:03d}",
                    cupom.moeda(item.total),
                    L,
                )
            )
        )
        for resto in partes[1:]:
            documento.append(BlocoTexto(pad_end(resto, L)))
    documento.append(BlocoTexto("-" * L))
    return documento


def _rodape_80(
    operador: str,
    local: str,
    tempo: str | None,
    despedida: str | None,
    L: int = LARGURA_RELATORIO,
) -> Documento:
    documento: Documento = [BlocoTexto("-" * L)]
    documento.append(BlocoTexto(pad_end(f"OPERADOR(A): {operador}", L)))
    esquerda = f"LOCAL: {local}"
    if tempo:
        direita = f"Permanência: {tempo}"
        documento.extend(
            BlocoTexto(linha)
            for linha in cupom.duas_colunas_ou_empilhado(esquerda, direita, L)
        )
    else:
        documento.append(BlocoTexto(pad_end(esquerda, L)))
    documento.append(BlocoTexto(centralizado(AVISO_FISCAL, L), negrito=True))
    if despedida:
        documento.append(BlocoTexto(centralizado(despedida, L)))
    documento.append(BlocoTexto("=" * L))
    return documento
