"""Onde a nuvem é configurada, e por que isso mora FORA do repositório e do `.exe`.

A chave de uma service account do Google dá escrita no Firestore do dono para
quem a tiver. Duas coisas decorrem disso, e as duas estão implementadas aqui:

**1. A configuração vive na pasta de dados do usuário**, ao lado do banco
(`core/caminhos.pasta_de_dados()` — `%APPDATA%\\SistemaLanchonete\\nuvem\\` na
máquina do pai, `~/.sistema_lanchonete/nuvem/` no desenvolvimento, a pasta do
`.exe` no modo portátil). Nada disso é `datas` do `packaging/app.spec`, que só
leva `alembic.ini`, `migrations/`, `resources/` e a semente — logo a credencial
**não pode** entrar no `.exe` por distração: não existe caminho que a leve para
lá. Pelo mesmo motivo ela não está no repositório: a pasta de dados nunca foi
parte dele.

O preço, dito por extenso para ninguém se surpreender: no modo portátil a
credencial viaja no pendrive junto com o banco, porque ali a pasta de dados É a
pasta do `.exe`. Quem monta o pendrive é `packaging/gerar_exe.py`, que copia
banco e fotos e não esta pasta — ela só existe lá se alguém a copiar à mão.

**2. Ausência não é erro.** Sem arquivo, sem projeto configurado ou com JSON
quebrado, `carregar()` devolve `None`, registra o motivo no `sistema_lanchonete.log` e o PDV
abre igual — é o estado normal de hoje, e continua sendo o estado normal de
qualquer máquina que não seja a do dono. A regra que não cai (`Projeto
Turing.md`): o caixa não depende da internet, e o espelho é um bônus que pode
não existir.

Nada aqui importa Qt nem o SDK do Google: é leitura de um JSON pequeno, e é
chamada no boot antes de a janela abrir.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from sistema_lanchonete.core.caminhos import pasta_de_dados
from sistema_lanchonete.core.resilience import logger_do_app

# A subpasta, dentro da pasta de dados, onde tudo da nuvem mora.
SUBPASTA = "nuvem"
NOME_DA_CONFIGURACAO = "nuvem.json"
NOME_PADRAO_DA_CREDENCIAL = "credencial.json"


@dataclass(frozen=True)
class ConfiguracaoDaNuvem:
    """Os três dados que o espelho precisa para existir.

    `projeto_id` é o projeto no console do Firebase (o do `project_id` da
    service account). `restaurante_id` é o dono do caminho
    `restaurantes/{id}/vendas` — separado do projeto de propósito, porque um dia
    dois food trucks podem dividir o mesmo projeto e não podem dividir as
    vendas.
    """

    projeto_id: str
    restaurante_id: str
    arquivo_da_credencial: Path
    # Desligada por padrão: ligar faz o PDV LER pedidos da nuvem e aplicar quitações
    # de consumo que o dono pede pelo app. Só `true` liga; ausente, `"sim"` ou `1` não.
    quitacao_remota: bool = False


def pasta_da_nuvem() -> Path:
    return pasta_de_dados() / SUBPASTA


def caminho_da_configuracao() -> Path:
    return pasta_da_nuvem() / NOME_DA_CONFIGURACAO


def carregar(caminho: Path | None = None) -> ConfiguracaoDaNuvem | None:
    """Lê `nuvem.json`. Devolve `None` — e nunca levanta — se não dá para usar.

    O que é conferido aqui é só o que se pode conferir sem rede: o arquivo
    existe, é JSON, tem os dois ids e aponta para uma credencial que está no
    disco. Se a credencial é válida, quem descobre é o Google, na primeira
    tentativa de envio, e a falha vira `ErroDaNuvem` permanente — visível na
    fila, sem derrubar nada.
    """
    caminho = caminho or caminho_da_configuracao()
    log = logger_do_app()
    if not caminho.is_file():
        log.info("Espelho da nuvem desligado: não existe %s", caminho)
        return None
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — JSON quebrado, arquivo binário, permissão
        log.exception("Espelho da nuvem desligado: não consegui ler %s", caminho)
        return None
    if not isinstance(bruto, dict):
        log.error("Espelho da nuvem desligado: %s não é um objeto JSON", caminho)
        return None

    projeto = str(bruto.get("projeto_id") or "").strip()
    restaurante = str(bruto.get("restaurante_id") or "").strip()
    if not projeto or not restaurante:
        log.error(
            "Espelho da nuvem desligado: %s precisa de 'projeto_id' e 'restaurante_id'",
            caminho,
        )
        return None

    credencial = _caminho_da_credencial(bruto.get("credencial"), caminho.parent)
    if not credencial.is_file():
        log.error("Espelho da nuvem desligado: credencial não encontrada em %s", credencial)
        return None
    return ConfiguracaoDaNuvem(
        projeto, restaurante, credencial, quitacao_remota=bruto.get("quitacao_remota") is True
    )


def _caminho_da_credencial(valor: object, pasta: Path) -> Path:
    """Relativo à pasta da configuração, para o par andar junto quando é copiado.

    Absoluto também vale, para quem preferir guardar a chave em outro lugar do
    disco — mas o padrão é o arquivo ao lado, que é o que o `docs/nuvem/` manda
    fazer e o que sobrevive a mover a pasta inteira.
    """
    nome = str(valor or NOME_PADRAO_DA_CREDENCIAL).strip() or NOME_PADRAO_DA_CREDENCIAL
    escrito = Path(nome).expanduser()
    return escrito if escrito.is_absolute() else pasta / escrito
