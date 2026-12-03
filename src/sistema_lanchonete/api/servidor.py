"""Sobe o servidor numa thread e o mantém de pé enquanto o PDV estiver aberto.

Três coisas que este módulo garante, e que são a diferença entre um servidor
embutido e um servidor que derruba o caixa:

**1. Ele nunca impede o PDV de abrir.** Porta ocupada, rede estranha, uvicorn
que não sobe: registra no `sistema_lanchonete.log`, avisa quem chamou e o PDV segue
vendendo. O pai do Vitor não pode ficar sem caixa porque o Wi-Fi está esquisito
— é a regra que não cai (`docs/nucleo-pdv/arquitetura.md`).

**2. Ele não segura o fechamento do programa.** `daemon=True` e nada de
`join()` no encerramento: quando a janela fecha, o processo morre e a thread vai
junto. Um servidor com requisição pendurada não pode virar um `.exe` que fica
no Gerenciador de Tarefas depois de o pai clicar no X.

**3. Ele não faz nada antes de a porta estar realmente aberta.** `subir()` só
volta depois que o uvicorn diz que está servindo (ou que desistiu), para a tela
de pareamento nunca desenhar um QR com um endereço que ainda não responde.
"""

from __future__ import annotations

import ipaddress
import socket
import threading
from dataclasses import dataclass

import uvicorn

from sistema_lanchonete.api.app import criar_app
from sistema_lanchonete.api.avisos import AvisarPedido, aviso_mudo
from sistema_lanchonete.api.contexto import AbridorDeContexto, abrir_contexto_de_producao
from sistema_lanchonete.core.resilience import logger_do_app

# A faixa do contrato. 8000 é a porta publicada; as dez seguintes existem
# porque a máquina do food truck é a mesma que já rodou outras coisas, e uma
# porta ocupada não pode significar "hoje o celular não funciona".
PORTA_INICIAL = 8000
PORTA_FINAL = 8010

# `0.0.0.0` e não `127.0.0.1`: o cliente é outro aparelho na mesma Wi-Fi. Em
# `localhost` o servidor subiria lindamente e nenhum celular o alcançaria.
ENDERECO_DE_ESCUTA = "0.0.0.0"

# Teto da espera até o uvicorn dizer que está servindo. Generoso para um
# Celeron carregando o app pela primeira vez, e curto o bastante para não
# atrasar visivelmente o boot se algo travar.
SEGUNDOS_ATE_DESISTIR = 15.0

# As faixas privadas (RFC 1918), na ordem de preferência de `ip_da_maquina`
# quando não há rota para fora: a de roteador doméstico primeiro, e 172.16/12
# por último, porque é nela que moram as placas virtuais (Hyper-V, WSL, Docker).
REDES_PRIVADAS = (
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
)


@dataclass(frozen=True)
class ServidorLocal:
    """O servidor de pé: por onde o celular entra e como se desliga."""

    porta: int
    ip: str
    _uvicorn: uvicorn.Server
    _thread: threading.Thread

    @property
    def url(self) -> str:
        """O endereço da hora em que o servidor subiu (é o que vai para o log do boot)."""
        return f"http://{self.ip}:{self.porta}"

    def url_atual(self) -> str:
        """O endereço de AGORA, para o QR do garçom e a chave do dono (2026-11-25).

        O servidor escuta em `0.0.0.0`, então continua atendendo quando o
        roteador troca o IP da máquina; o que ficava velho era o endereço
        anunciado. Recalcular custa um socket UDP sem pacote nenhum.
        """
        return f"http://{ip_da_maquina()}:{self.porta}"

    def encerrar(self, segundos: float = 3.0) -> None:
        """Pede parada e espera um pouco. Usado pela suíte; o PDV só morre."""
        self._uvicorn.should_exit = True
        self._thread.join(timeout=segundos)

    @property
    def vivo(self) -> bool:
        return self._thread.is_alive()


def ip_da_maquina() -> str:
    """O IP desta máquina na rede local, do jeito que o celular vai alcançá-la.

    O truque do socket UDP: abrir um "destino" na internet não manda pacote
    nenhum (UDP não conecta), mas faz o sistema escolher a placa de rede que
    ele usaria — e é o IP dessa placa que o celular consegue alcançar.
    `gethostbyname(gethostname())` seria o caminho óbvio e devolve `127.0.0.1`
    em boa parte das máquinas Windows, ou o IP de uma placa virtual.

    O truque precisa de gateway padrão: no Wi-Fi do food truck sem internet o
    roteador não dá rota para fora e o `connect` falha. Aí vale o IP de uma
    placa numa rede privada (`_ip_privado_das_placas`), que é o que o celular
    na mesma Wi-Fi alcança.

    Sem rede nenhuma, devolve `127.0.0.1`: o QR fica inútil, mas a tela mostra
    o endereço de verdade em vez de estourar, e quem lê entende que precisa
    ligar o Wi-Fi.
    """
    tomada = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        tomada.connect(("8.8.8.8", 80))
        return tomada.getsockname()[0]
    except OSError:
        return _ip_privado_das_placas() or "127.0.0.1"
    finally:
        tomada.close()


def _ip_privado_das_placas() -> str | None:
    """Um IP desta máquina numa rede privada, sem precisar de rota, ou `None`.

    `getaddrinfo(gethostname())` lista os IPs que o sistema associa ao nome da
    máquina (no Windows, um por placa ligada). Loopback, link-local e IP
    público ficam de fora; entre os privados manda a ordem de `REDES_PRIVADAS`.
    Só biblioteca padrão: nada de `psutil`/`netifaces` no PDV (regra 3).
    """
    try:
        enderecos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return None
    ips = [ipaddress.ip_address(ip) for ip in dict.fromkeys(e[4][0] for e in enderecos)]
    for rede in REDES_PRIVADAS:
        for ip in ips:
            if ip in rede:
                return str(ip)
    return None


def primeira_porta_livre(inicio: int = PORTA_INICIAL, fim: int = PORTA_FINAL) -> int | None:
    """A primeira porta da faixa que aceita `bind`, ou `None` se todas estiverem ocupadas.

    Há uma corrida embutida — entre testar e o uvicorn subir, alguém pode tomar
    a porta — e ela é aceitável: o `bind` do uvicorn falharia, `subir()`
    registraria no log e o PDV seguiria em frente. Prender a porta aqui para
    entregá-la pronta ao uvicorn custaria mais complexidade do que o caso
    justifica numa máquina onde só este programa roda.
    """
    for porta in range(inicio, fim + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tomada:
            tomada.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                tomada.bind((ENDERECO_DE_ESCUTA, porta))
            except OSError:
                continue
            return porta
    return None


def subir(
    abrir_contexto: AbridorDeContexto = abrir_contexto_de_producao,
    porta: int | None = None,
    avisar_pedido: AvisarPedido = aviso_mudo,
) -> ServidorLocal | None:
    """Sobe o servidor numa thread daemon. `None` quando não foi possível.

    **Nunca levanta.** Quem chama é o boot do PDV, e nenhuma falha daqui pode
    virar um programa que não abre — o retorno `None` já diz tudo que a tela de
    pareamento precisa saber para mostrar "o servidor não está no ar".
    """
    escolhida = porta if porta is not None else primeira_porta_livre()
    if escolhida is None:
        logger_do_app().error(
            "Nenhuma porta livre entre %s e %s: o app do atendente não vai conseguir "
            "falar com o caixa. O PDV continua funcionando normalmente.",
            PORTA_INICIAL,
            PORTA_FINAL,
        )
        return None

    config = uvicorn.Config(
        criar_app(abrir_contexto, avisar_pedido),
        host=ENDERECO_DE_ESCUTA,
        port=escolhida,
        # O uvicorn reconfigura o `logging` inteiro do processo quando pode, e
        # aqui isso arrancaria os handlers do escudo (`Mitigação de Falhas.md`
        # §1.1) — o `sistema_lanchonete.log` pararia de receber os erros do PDV por causa
        # de um servidor HTTP. Desligado, ele usa os loggers como estão.
        log_config=None,
        # Sem linha de acesso por requisição: numa noite cheia são centenas de
        # linhas por hora empurrando para fora do `sistema_lanchonete.log` o que importa.
        access_log=False,
    )
    servidor = uvicorn.Server(config)
    thread = threading.Thread(
        target=_rodar, args=(servidor,), name="servidor-rede-local", daemon=True
    )
    thread.start()

    if not _esperar_subir(servidor, thread):
        logger_do_app().error(
            "O servidor da rede local não subiu na porta %s. O PDV continua "
            "funcionando normalmente.",
            escolhida,
        )
        return None

    local = ServidorLocal(porta=escolhida, ip=ip_da_maquina(), _uvicorn=servidor, _thread=thread)
    logger_do_app().info("Servidor da rede local no ar em %s", local.url)
    return local


def _rodar(servidor: uvicorn.Server) -> None:
    """O corpo da thread. Engole o erro para o log, nunca para o `stderr`.

    Uma exceção solta aqui cairia no espelho do `stderr` do escudo e apareceria
    como ERRO do app inteiro, dando a entender que o PDV quebrou — quando o que
    quebrou foi só o atendimento pelo celular.
    """
    try:
        servidor.run()
    except Exception:  # noqa: BLE001
        logger_do_app().exception("O servidor da rede local caiu")


def _esperar_subir(servidor: uvicorn.Server, thread: threading.Thread) -> bool:
    """Espera o uvicorn declarar que está servindo. `False` se morreu ou demorou."""
    limite = threading.Event()
    passo = 0.05
    tentativas = int(SEGUNDOS_ATE_DESISTIR / passo)
    for _ in range(tentativas):
        if servidor.started:
            return True
        if not thread.is_alive():
            return False
        limite.wait(passo)
    return False
