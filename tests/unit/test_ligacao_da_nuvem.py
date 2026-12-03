"""A ligação do espelho no boot (V2 Fase 3).

Um teste só importa de verdade aqui, e os outros existem para sustentá-lo: o
boot de uma máquina sem nuvem — que é toda máquina hoje, inclusive a do pai do
Vitor até a Fase 4 — não pode nem levantar nem subir thread nenhuma.
"""

from __future__ import annotations

from pathlib import Path

from sistema_lanchonete.nuvem import ligacao
from sistema_lanchonete.nuvem.credenciais import ConfiguracaoDaNuvem


def test_maquina_sem_nuvem_nao_sobe_nada(monkeypatch):
    monkeypatch.setattr(ligacao.credenciais, "carregar", lambda: None)
    subidas = []
    monkeypatch.setattr(
        ligacao.worker, "subir", lambda *a, **k: subidas.append(a) or None
    )
    assert ligacao.ligar() is None
    assert subidas == [(None, None)]  # `subir` recebe os dois `None` e devolve `None`


def test_configuracao_quebrada_nao_derruba_o_boot(monkeypatch):
    """O cinto do `ligar()`: mesmo que as duas promessas de não levantar falhem."""

    def explodir():
        raise RuntimeError("disco ruim")

    monkeypatch.setattr(ligacao.credenciais, "carregar", explodir)
    assert ligacao.ligar() is None


def test_configurada_sobe_com_o_restaurante_certo(monkeypatch):
    """O `restaurante_id` é quem decide o caminho `restaurantes/{id}/vendas`."""
    config = ConfiguracaoDaNuvem("turing-prod", "foodtruck", Path("chave.json"))
    monkeypatch.setattr(ligacao.credenciais, "carregar", lambda: config)
    monkeypatch.setattr(ligacao.firestore, "abrir", lambda c: "cliente-falso")

    recebidos = {}
    monkeypatch.setattr(
        ligacao.worker,
        "subir",
        lambda cliente, restaurante, **_: recebidos.update(
            cliente=cliente, restaurante=restaurante
        )
        or "worker-falso",
    )
    assert ligacao.ligar() == "worker-falso"
    assert recebidos == {"cliente": "cliente-falso", "restaurante": "foodtruck"}


def test_cliente_que_nao_abriu_nao_sobe_worker(monkeypatch):
    """Sem `google-auth` ou com credencial ilegível: configurado, mas sem nuvem."""
    config = ConfiguracaoDaNuvem("p", "r", Path("chave.json"))
    monkeypatch.setattr(ligacao.credenciais, "carregar", lambda: config)
    monkeypatch.setattr(ligacao.firestore, "abrir", lambda c: None)
    assert ligacao.ligar() is None


def test_quitacao_remota_desligada_nao_passa_leitor_nenhum(monkeypatch):
    """O PDV não lê nada da nuvem sem a chave: `subir` recebe só os dois argumentos de sempre."""
    config = ConfiguracaoDaNuvem("turing-prod", "foodtruck", Path("chave.json"))
    chamadas = []
    monkeypatch.setattr(ligacao.credenciais, "carregar", lambda: config)
    monkeypatch.setattr(ligacao.firestore, "abrir", lambda c: "cliente")
    monkeypatch.setattr(ligacao.worker, "subir", lambda *a, **k: chamadas.append((a, k)) or None)
    endereco = lambda: "http://192.168.0.12:8000"  # noqa: E731
    ligacao.ligar(url_da_rede=endereco)
    assert chamadas == [(("cliente", "foodtruck"), {"url_da_rede": endereco})]


def test_quitacao_remota_ligada_passa_o_cliente_como_leitor_de_pedidos(monkeypatch):
    config = ConfiguracaoDaNuvem("turing-prod", "foodtruck", Path("chave.json"), quitacao_remota=True)
    chamadas = []
    monkeypatch.setattr(ligacao.credenciais, "carregar", lambda: config)
    monkeypatch.setattr(ligacao.firestore, "abrir", lambda c: "cliente")
    monkeypatch.setattr(ligacao.worker, "subir", lambda *a, **k: chamadas.append((a, k)) or None)
    endereco = lambda: "http://192.168.0.12:8000"  # noqa: E731
    ligacao.ligar(url_da_rede=endereco)
    assert chamadas == [
        (("cliente", "foodtruck"), {"leitor_de_pedidos": "cliente", "url_da_rede": endereco})
    ]
