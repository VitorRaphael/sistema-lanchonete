"""Onde o programa lê e grava — e a garantia de que o `.exe` não conhece o banco antigo.

A máquina do food truck já rodou um `.exe` de testes que gravou em
`~/.sistema_lanchonete/`. Estes testes trancam as duas metades da promessa do
`core/caminhos.py`: em desenvolvimento nada mudou, e empacotado o programa só
conhece `%APPDATA%\\SistemaLanchonete` — nem a pasta velha, nem a variável de
ambiente que poderia apontar para ela.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

import sistema_lanchonete
from sistema_lanchonete.core import caminhos, resilience

RAIZ_DO_REPO = Path(sistema_lanchonete.__file__).resolve().parents[2]


@pytest.fixture
def desenvolvimento(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delenv(caminhos.VARIAVEL_DO_BANCO, raising=False)


@pytest.fixture
def empacotado(tmp_path, monkeypatch):
    """Simula o processo de dentro do `.exe`, com uma variável esquecida apontando para o banco velho."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "_MEI123"), raising=False)
    (tmp_path / "Downloads").mkdir()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Downloads" / "SistemaLanchonete.exe"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData" / "Roaming"))
    monkeypatch.setenv(caminhos.VARIAVEL_DO_BANCO, str(Path.home() / ".sistema_lanchonete" / "sistema_lanchonete.db"))
    return tmp_path


def test_desenvolvimento_continua_na_pasta_de_trabalho(desenvolvimento):
    assert caminhos.empacotado() is False
    assert caminhos.pasta_de_dados() == Path.home() / ".sistema_lanchonete"
    assert caminhos.caminho_do_banco() == Path.home() / ".sistema_lanchonete" / "sistema_lanchonete.db"
    assert caminhos.raiz_de_recursos() == RAIZ_DO_REPO
    assert caminhos.recurso("alembic.ini").is_file()


def test_desenvolvimento_respeita_a_variavel_do_banco(desenvolvimento, tmp_path, monkeypatch):
    descartavel = tmp_path / "teste" / "loja.db"
    monkeypatch.setenv(caminhos.VARIAVEL_DO_BANCO, str(descartavel))

    assert caminhos.caminho_do_banco() == descartavel
    assert caminhos.pasta_de_dados() == descartavel.parent


def test_empacotado_usa_so_a_pasta_propria_da_versao(empacotado):
    pasta = empacotado / "AppData" / "Roaming" / "SistemaLanchonete"

    assert caminhos.empacotado() is True
    assert caminhos.pasta_de_dados() == pasta
    assert caminhos.caminho_do_banco() == pasta / "sistema_lanchonete.db"
    assert resilience.caminho_do_log() == pasta / "logs" / "sistema_lanchonete.log"


def test_empacotado_ignora_a_variavel_que_apontaria_para_o_banco_antigo(empacotado):
    """A variável foi sugerida no DEPLOYMENT.md antigo para fixar o banco na máquina do
    pai. Esquecida no Windows dele, levaria o programa novo direto para o banco velho."""
    assert ".sistema_lanchonete" not in str(caminhos.caminho_do_banco())
    assert ".sistema_lanchonete" not in str(caminhos.pasta_de_dados())


def test_empacotado_sem_appdata_cai_no_roaming_do_usuario(empacotado, monkeypatch):
    monkeypatch.delenv("APPDATA")

    assert caminhos.pasta_de_dados() == Path.home() / "AppData" / "Roaming" / "SistemaLanchonete"


@pytest.fixture
def pendrive(empacotado, monkeypatch):
    """A pasta `App_Pendrive`: o `.exe` com o banco ao lado."""
    pasta = empacotado / "E" / "App_Pendrive"
    pasta.mkdir(parents=True)
    (pasta / "sistema_lanchonete.db").write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(pasta / "SistemaLanchonete.exe"))
    return pasta


def test_exe_sem_banco_ao_lado_nao_e_portatil(empacotado):
    assert caminhos.portatil() is False
    assert caminhos.pasta_de_dados() == empacotado / "AppData" / "Roaming" / "SistemaLanchonete"


def test_exe_com_o_banco_ao_lado_grava_tudo_na_propria_pasta(pendrive):
    assert caminhos.portatil() is True
    assert caminhos.pasta_de_dados() == pendrive
    assert caminhos.caminho_do_banco() == pendrive / "sistema_lanchonete.db"
    assert resilience.caminho_do_log() == pendrive / "logs" / "sistema_lanchonete.log"


def test_portatil_segue_o_exe_e_nao_a_pasta_atual(pendrive, tmp_path, monkeypatch):
    """Um atalho com "Iniciar em" apontando para outro lugar não troca o banco."""
    outra = tmp_path / "Desktop"
    outra.mkdir()
    (outra / "sistema_lanchonete.db").write_bytes(b"")
    monkeypatch.chdir(outra)

    assert caminhos.caminho_do_banco() == pendrive / "sistema_lanchonete.db"


def test_portatil_acompanha_a_pasta_quando_ela_e_copiada(pendrive, tmp_path, monkeypatch):
    """Do pendrive (E:) para o C:: o caminho é lido do `.exe` em execução, nunca gravado."""
    copia = tmp_path / "C" / "SistemaLanchonete"
    copia.mkdir(parents=True)
    (copia / "sistema_lanchonete.db").write_bytes(b"")
    monkeypatch.setattr(sys, "executable", str(copia / "SistemaLanchonete.exe"))

    assert caminhos.caminho_do_banco() == copia / "sistema_lanchonete.db"


def test_portatil_so_vale_no_exe(pendrive, monkeypatch):
    """Rodando do código-fonte, um banco esquecido ao lado do `python.exe` não muda nada."""
    monkeypatch.delattr(sys, "frozen")
    monkeypatch.delenv(caminhos.VARIAVEL_DO_BANCO)

    assert caminhos.portatil() is False
    assert caminhos.caminho_do_banco() == Path.home() / ".sistema_lanchonete" / "sistema_lanchonete.db"


def test_pasta_com_algo_chamado_sistema_lanchonete_db_que_nao_e_arquivo_nao_e_portatil(empacotado, monkeypatch):
    pasta = empacotado / "Estranha"
    (pasta / "sistema_lanchonete.db").mkdir(parents=True)
    monkeypatch.setattr(sys, "executable", str(pasta / "SistemaLanchonete.exe"))

    assert caminhos.portatil() is False


def test_empacotado_le_recursos_da_pasta_de_extracao(empacotado):
    assert caminhos.raiz_de_recursos() == empacotado / "_MEI123"
    assert caminhos.recurso("semente") == empacotado / "_MEI123" / "semente"


def test_nenhum_modulo_monta_a_pasta_de_dados_por_conta_propria():
    """Varredura: quem precisar da pasta de dados pede a `core/caminhos.py`.

    Foram quatro cópias da mesma regra (banco, log, fotos, cupons) antes de ela
    ter lugar próprio; a dos cupons ignorava a variável de ambiente e, no `.exe`,
    teria continuado gravando na pasta do programa anterior.
    """
    fonte = RAIZ_DO_REPO / "src" / "sistema_lanchonete"
    permitido = fonte / "core" / "caminhos.py"
    reincidentes = [
        str(arquivo.relative_to(fonte))
        for arquivo in fonte.rglob("*.py")
        if arquivo != permitido
        and any(
            trecho in linha
            for linha in arquivo.read_text(encoding="utf-8").splitlines()
            if not linha.lstrip().startswith("#")
            for trecho in ('".sistema_lanchonete"', "Path.home()", "SISTEMA_LANCHONETE_DB\"")
        )
    ]
    assert reincidentes == []


def test_unit_of_work_sem_fabrica_abre_o_banco_temporario_da_sessao_e_nao_o_real():
    """Trava global da suíte (B1 / A4-S4): `UnitOfWork()` sem argumentos abre o
    banco temporário criado pela sessão do pytest, nunca os bancos da loja."""
    import tests.conftest as conftest_raiz
    from sistema_lanchonete.repository import base
    from sistema_lanchonete.repository.unit_of_work import UnitOfWork

    pasta_sessao = getattr(conftest_raiz, "PASTA_TEMPORARIA_SESSAO", None)
    assert pasta_sessao is not None, "conftest.py precisa isolar SISTEMA_LANCHONETE_DB numa pasta temporária da sessão"

    with UnitOfWork() as uow:
        caminho_engine = Path(uow.session.get_bind().url.database).resolve()

    assert caminho_engine == base.DB_PATH.resolve()
    assert caminho_engine.is_relative_to(pasta_sessao.resolve())
    for nome_proibido in (
        ".sistema_lanchonete",
        ".sistema_lanchonete_teste",
        ".sistema_lanchonete_apresentacao_teste",
    ):
        pasta_proibida = (Path.home() / nome_proibido).resolve()
        assert not caminho_engine.is_relative_to(pasta_proibida)


@pytest.mark.parametrize(
    "pasta_proibida",
    [
        ".sistema_lanchonete",
        ".sistema_lanchonete_teste",
        ".sistema_lanchonete_apresentacao_teste",
    ],
)
def test_trava_da_suite_bloqueia_pastas_de_banco_da_loja(pasta_proibida):
    import tests.conftest as conftest_raiz

    caminho_proibido = Path.home() / pasta_proibida / "sistema_lanchonete.db"
    with pytest.raises(RuntimeError, match="pasta protegida"):
        conftest_raiz.garantir_banco_de_teste_seguro(caminho_proibido)



@pytest.mark.parametrize(
    "nome, esperado",
    [
        (".sistema_lanchonete_apresentacao_teste", True),  # o "PVD teste"
        (".sistema_lanchonete_teste", True),
        ("SistemaLanchonete", False),  # a máquina do pai (%APPDATA%)
        (".sistema_lanchonete", False),  # o banco de trabalho do Vitor
        ("sistema_lanchonete_pytest_ab12cd", False),  # a pasta da própria suíte
    ],
)
def test_pasta_de_teste_e_a_pasta_de_dados_terminada_em_teste(tmp_path, nome, esperado):
    """A mesma regra do selo "-TESTE-" do login, num lugar só."""
    assert caminhos.pasta_de_teste(tmp_path / nome) is esperado
