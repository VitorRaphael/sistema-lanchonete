from decimal import Decimal

from sqlalchemy.orm import Session

from sistema_lanchonete.domain.categoria import Categoria
from sistema_lanchonete.domain.combo_item import ComboItem
from sistema_lanchonete.domain.enums import PerfilUsuario, TipoAtendimento
from sistema_lanchonete.domain.funcionario import Funcionario
from sistema_lanchonete.domain.produto import Produto
from sistema_lanchonete.domain.usuario import Usuario
from sistema_lanchonete.repository.base import SessionLocal
from sistema_lanchonete.repository.preferencia_repository import (
    BOOTSTRAP_CONCLUIDO,
    SIM,
    PreferenciaRepository,
)


# Os dois operadores de turno do primeiro boot, cada um com perfil GERENTE
# (abrir e fechar o caixa exige perfil gerencial, ver `caixa_service.abrir`).
# A lanchonete abre de manhã e à tarde; nunca há dois caixas ao mesmo tempo.
# A senha de login vive em `LojaConfig` (Nível 1), não aqui.
NOME_CAIXA_MANHA = "Caixa Manhã"
TURNO_HORARIO_MANHA = "T1 · Manhã · 07h–12h"
NOME_CAIXA_TARDE = "Caixa Tarde"
TURNO_HORARIO_TARDE = "T2 · Tarde · 12h–18h"

PRONTO = TipoAtendimento.PRONTO
CHAPA = TipoAtendimento.PREPARO_LOCAL

# Cardápio de DEMONSTRAÇÃO, fictício, de uma lanchonete de faculdade: existe
# para a loja nascer usável e a apresentação ter o que mostrar. A dona troca
# preços e itens na Central de Loja (Cardápio) antes de vender. `CHAPA` é o
# que vai para a chapa (comanda de preparo e senha); `PRONTO` sai na hora.
CARDAPIO: dict[str, dict[str, tuple[str, TipoAtendimento]]] = {
    "Salgados": {
        "Coxinha": ("7.50", PRONTO),
        "Esfiha de carne": ("7.00", PRONTO),
        "Enroladinho de salsicha": ("6.50", PRONTO),
        "Empada de frango": ("7.50", PRONTO),
        "Pão de queijo": ("4.00", PRONTO),
    },
    "Na chapa": {
        "Pão na chapa": ("6.00", CHAPA),
        "Pão com ovo": ("7.50", CHAPA),
        "Misto quente": ("9.00", CHAPA),
        "Queijo quente": ("8.00", CHAPA),
        "Omelete": ("12.00", CHAPA),
    },
    "Cafés": {
        "Café expresso": ("5.00", PRONTO),
        "Café com leite": ("6.00", PRONTO),
        "Pingado": ("4.50", PRONTO),
    },
    "Bebidas": {
        "Guaracamp": ("4.00", PRONTO),
        "Água sem gás 500 ml": ("3.50", PRONTO),
        "Água com gás 500 ml": ("4.00", PRONTO),
        "Refrigerante lata Coca-Cola": ("6.00", PRONTO),
        "Refrigerante lata Guaraná": ("6.00", PRONTO),
        "Refrigerante lata Coca-Cola Zero": ("6.00", PRONTO),
        "Suco de laranja 300 ml": ("8.00", PRONTO),
    },
    "Doces": {
        "Bolo de pote": ("9.00", PRONTO),
        "Brigadeiro": ("3.00", PRONTO),
        "Barra de cereal": ("3.50", PRONTO),
    },
}

# Combos: preço próprio, cadastrado pela dona (D05: não há desconto no caixa).
CATEGORIA_COMBOS = "Combos"
COMBOS = {
    "Combo Café da Manhã": {
        "descricao": "Pão na chapa + café com leite",
        "preco": "11.00",
        "itens": {"Pão na chapa": 1, "Café com leite": 1},
    },
    "Combo Estudante": {
        "descricao": "Misto quente + Guaracamp",
        "preco": "12.00",
        "itens": {"Misto quente": 1, "Guaracamp": 1},
    },
}


def seed_usuarios_turno(session: Session) -> None:
    # Sem PIN pessoal (§3.13, cascata unificada): o `Usuario` só existe pra
    # identificar QUEM está logando no dropdown da tela de login — a senha
    # em si (Nível 1, padrão "26407200") vive em `LojaConfig`, bootstrapada
    # por `LojaConfigService.obter_ou_criar()`, não aqui.
    if session.query(Usuario).count() > 0:
        return
    for nome in (NOME_CAIXA_MANHA, NOME_CAIXA_TARDE):
        session.add(
            Usuario(
                nome=nome,
                perfil=PerfilUsuario.GERENTE,
            )
        )


def seed_funcionarios_turno(session: Session) -> None:
    # Idempotente por nome (não por contagem). Sai no fim do P2, junto com o
    # cadastro de funcionários (o caixa usa só o `Usuario` do login).
    existentes = {
        f.nome for f in session.query(Funcionario.nome).filter(
            Funcionario.nome.in_([NOME_CAIXA_MANHA, NOME_CAIXA_TARDE])
        )
    }
    for nome, turno_horario in (
        (NOME_CAIXA_MANHA, TURNO_HORARIO_MANHA),
        (NOME_CAIXA_TARDE, TURNO_HORARIO_TARDE),
    ):
        if nome not in existentes:
            session.add(
                Funcionario(
                    nome=nome,
                    cargo="Caixa",
                    ativo=True,
                    saldo_devedor=Decimal("0"),
                    turno_horario=turno_horario,
                )
            )


def seed_cardapio(session: Session) -> None:
    categorias_existentes = {c.nome: c for c in session.query(Categoria).all()}
    produtos_existentes = {p.nome for p in session.query(Produto.nome).all()}

    for nome_categoria, itens in CARDAPIO.items():
        categoria = categorias_existentes.get(nome_categoria)
        if categoria is None:
            categoria = Categoria(nome=nome_categoria)
            session.add(categoria)
            session.flush()
            categorias_existentes[nome_categoria] = categoria

        for nome_produto, (preco, tipo) in itens.items():
            if nome_produto not in produtos_existentes:
                session.add(
                    Produto(
                        nome=nome_produto,
                        preco=Decimal(preco),
                        categoria_id=categoria.id,
                        tipo_atendimento=tipo,
                    )
                )
                produtos_existentes.add(nome_produto)


def seed_combos(session: Session) -> None:
    categoria = session.query(Categoria).filter_by(nome=CATEGORIA_COMBOS).first()
    if categoria is None:
        categoria = Categoria(nome=CATEGORIA_COMBOS)
        session.add(categoria)
        session.flush()

    produtos_por_nome = {p.nome: p for p in session.query(Produto).all()}
    combos_existentes = {p.nome for p in session.query(Produto.nome).all()}

    for nome_combo, dados in COMBOS.items():
        if nome_combo in combos_existentes:
            continue

        combo = Produto(
            nome=nome_combo,
            preco=Decimal(dados["preco"]),
            descricao=dados.get("descricao"),
            categoria_id=categoria.id,
            is_combo=True,
        )
        session.add(combo)
        session.flush()

        for nome_item, quantidade in dados["itens"].items():
            componente = produtos_por_nome[nome_item]
            session.add(
                ComboItem(
                    quantidade=quantidade,
                    combo_id=combo.id,
                    produto_id=componente.id,
                )
            )


def bootstrap_ja_rodou(session: Session) -> bool:
    """O banco já foi povoado alguma vez?

    A marca é uma linha em `preferencias` (ver `PreferenciaRepository`), e não
    "a tabela tem registros": contar linhas é justamente o que trouxe o defeito
    de volta — apagar tudo faria a contagem zerar e o seed reabastecer.
    """
    return PreferenciaRepository(session).existe(BOOTSTRAP_CONCLUIDO)


def run_seed() -> None:
    """Povoa o banco recém-criado — **uma vez, e nunca mais**.

    ## Por que a marca existe

    Cada `seed_*` daqui é idempotente por conta própria: `seed_cardapio` pula o produto cujo nome já
    existe, `seed_funcionarios_turno` pula o turno já cadastrado. Idempotente,
    porém, é o mesmo que **restaurador**: um registro que o Vitor apagou na
    tela deixa de existir, o seed do boot seguinte não o encontra, conclui que
    "falta" e o cria de novo.

    Foi exatamente o defeito relatado — o operador de turno excluído em
    Funcionários reaparecia no boot seguinte —, e ele não era só dos turnos: o
    produto e a categoria excluídos no Cardápio voltavam pelo mesmo caminho.

    A marca troca o critério de "o que falta no banco" por "este banco já
    nasceu": gravada no primeiro boot bem-sucedido, ela faz toda abertura
    seguinte sair na primeira linha, sem consultar nem gravar nada. Uma
    exclusão feita pelo usuário passa a ser definitiva, que é o que uma
    exclusão significa.

    Banco novo continua nascendo completo (cardápio de demonstração, dois turnos):
    quem instalou o programa hoje não perde nada.
    """
    with SessionLocal() as session:
        if bootstrap_ja_rodou(session):
            return
        seed_usuarios_turno(session)
        seed_funcionarios_turno(session)
        seed_cardapio(session)
        seed_combos(session)
        # A marca entra no MESMO commit do que ela marca: se a energia cair no
        # meio, ou o cardápio inteiro está gravado e marcado, ou nada está — e
        # no segundo caso o boot seguinte refaz o povoamento do zero, que é o
        # comportamento certo para um banco que nunca chegou a nascer.
        PreferenciaRepository(session).definir(BOOTSTRAP_CONCLUIDO, SIM)
        session.commit()


if __name__ == "__main__":
    run_seed()
