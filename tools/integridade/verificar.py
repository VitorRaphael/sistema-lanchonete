#!/usr/bin/env python3
"""Guarda de integridade do repositório público do Sistema Lanchonete.

O repositório é público e proprietário, e documenta um trabalho feito para uma
cliente real. Este script impede que dados pessoais, dados da cliente, segredos
e configurações pessoais e de IA entrem em qualquer commit. Usa só a
biblioteca padrão para rodar igual nos hooks do git e no CI.

Modos:
    --staged             o que está no stage (hook pre-commit)
    --mensagem ARQ       a mensagem do commit (hook commit-msg)
    --pre-push REMOTO    os commits que vão subir (hook pre-push; refs no stdin)
    --commits FAIXA      commits de uma faixa do git (ex.: origin/main..HEAD ou HEAD)
    --arvore             todos os arquivos versionados no estado atual

Além dos padrões genéricos daqui, lê padrões privados (valores reais que não
podem aparecer nem neste arquivo) de ~/.config/integridade/padroes-privados.txt,
ou do arquivo indicado em INTEGRIDADE_PADROES: um texto por linha, sem
diferenciar maiúsculas, e linhas com # são comentários. No CI esse arquivo não
existe e valem só os padrões genéricos.

Falso positivo: escreva `integridade: permitir` na mesma linha. Use só quando
o valor for comprovadamente fictício.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

PERMITIR = "integridade: permitir"
ZERO = "0" * 40

# Arquivos que nunca entram no repositório: configurações pessoais e de IA,
# segredos e dados reais da loja.
CAMINHOS_PROIBIDOS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(p), motivo)
    for p, motivo in [
        (r"(^|/)(CLAUDE|AGENTS|GEMINI)\.md$", "instruções pessoais de IA"),
        (r"(^|/)\.(claude|gemini|agents?|cursor)/", "configuração pessoal de IA"),
        (r"^CONTEXT\.md$", "contexto pessoal de sessão"),
        (r"^Sistema Lanchonete\.md$", "nota pessoal (cofre Obsidian)"),
        (r"^cerebro/", "cofre Obsidian pessoal"),
        (r"(^|/)\.obsidian/", "cofre Obsidian pessoal"),
        (r"^docs/auditoria/", "relatórios de auditoria das IAs"),
        (r"relatorios-agy/|PROMPT-AGY", "prompts e relatórios do AGY"),
        (r"diario-context", "diário pessoal de sessão"),
        (r"^docs/midia-linkedin/", "material pessoal de divulgação"),
        (r"^graphify-out/", "grafo gerado localmente"),
        (r"(^|/)\.env$|(^|/)\.env\.(?!example$)[^/]+$", "variáveis locais (segredos)"),
        (r"\.(db|db-journal|sqlite|sqlite3)$", "banco de dados (pode ter venda real)"),
        (r"^backups/", "cópia do banco com venda real"),
        (r"(^|/)credencia[^/]*\.json$|service[-_]?account[^/]*\.json$", "credencial"),
        (r"google-services\.json$|GoogleService-Info\.plist$", "credencial do Firebase nativo"),
        (r"\.(jks|keystore|p12|p8|pem|key|mobileprovision)$", "chave de assinatura"),
        (r"^App_Pendrive", "pasta portátil com banco e fotos reais"),
        (r"^docs/fotos-cliente/", "foto da loja ou da máquina da cliente"),
    ]
]

# Conteúdo que nunca entra: segredos e dados pessoais em formato genérico.
PADROES: list[tuple[str, re.Pattern[str]]] = [
    (nome, re.compile(p))
    for nome, p in [
        ("chave de API do Google/Firebase", r"AIza[0-9A-Za-z_\-]{35}"),
        ("chave privada", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
        ("token do GitHub", r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})"),
        ("chave de API de IA", r"\bsk-(ant-)?[A-Za-z0-9_\-]{32,}"),
        ("token do Slack", r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
        ("chave da AWS", r"\bAKIA[0-9A-Z]{16}\b"),
        ("e-mail pessoal",
         r"[A-Za-z0-9._%+\-]+@(gmail|googlemail|hotmail|outlook|yahoo|icloud|live|bol|uol|terra)\.com(\.br)?\b"),
        ("caminho pessoal (Linux)", r"/home/(?!usuario\b|teste)[a-z_][a-z0-9_\-]*"),
        ("caminho pessoal (Windows)",
         r"\b[A-Za-z]:\\{1,2}(Vitor Raphael|(Users|Usuarios|Usuários)\\{1,2}(?!(vitor|usuario|teste)\b)[A-Za-z])"),
        ("rede Tailscale real", r"\btail(?!net-exemplo)[0-9a-f]{4,}\.ts\.net\b"),
    ]
]

CPF = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
CNPJ = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")
# Documentos fictícios de exemplo que passam no dígito verificador.
DOCUMENTOS_DE_EXEMPLO = {"123.456.789-09", "11.222.333/0001-81"}

EMAILS_DE_AUTOR_ACEITOS = {"noreply@github.com", "noreply@anthropic.com"}
SUFIXO_NOREPLY = "@users.noreply.github.com"

FRASE_DA_LICENCA = "Todos os direitos reservados"


def git(*args: str, entrada: str | None = None) -> str:
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        input=entrada, check=True,
    ).stdout


def _digitos_ok(numeros: str, pesos_1: list[int], pesos_2: list[int]) -> bool:
    if len(set(numeros)) == 1:
        return False
    corpo = [int(c) for c in numeros[: len(pesos_1)]]
    d1 = sum(a * b for a, b in zip(corpo, pesos_1)) % 11
    d1 = 0 if d1 < 2 else 11 - d1
    corpo.append(d1)
    d2 = sum(a * b for a, b in zip(corpo, pesos_2)) % 11
    d2 = 0 if d2 < 2 else 11 - d2
    return numeros[-2:] == f"{d1}{d2}"


def cpf_valido(texto: str) -> bool:
    n = re.sub(r"\D", "", texto)
    return _digitos_ok(n, list(range(10, 1, -1)), list(range(11, 1, -1)))


def cnpj_valido(texto: str) -> bool:
    n = re.sub(r"\D", "", texto)
    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    return _digitos_ok(n, p1, [6] + p1)


def padroes_privados() -> list[str]:
    caminho = Path(os.environ.get(
        "INTEGRIDADE_PADROES", Path.home() / ".config" / "integridade" / "padroes-privados.txt"))
    if not caminho.is_file():
        return []
    itens = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#"):
            itens.append(linha.lower())
    return itens


class Relatorio:
    def __init__(self) -> None:
        self.problemas: list[str] = []
        self.privados = padroes_privados()

    def falha(self, onde: str, o_que: str) -> None:
        self.problemas.append(f"  {onde}: {o_que}")

    def caminho(self, caminho: str, onde: str) -> None:
        for regex, motivo in CAMINHOS_PROIBIDOS:
            if regex.search(caminho):
                self.falha(onde, f"arquivo proibido `{caminho}` ({motivo})")
                return

    def texto(self, texto: str, onde: str) -> None:
        for numero, linha in enumerate(texto.splitlines(), 1):
            if PERMITIR in linha:
                continue
            local = f"{onde}:{numero}"
            for nome, regex in PADROES:
                if regex.search(linha):
                    self.falha(local, nome)
            for achado in CPF.findall(linha):
                if achado not in DOCUMENTOS_DE_EXEMPLO and cpf_valido(achado):
                    self.falha(local, "CPF válido (use 123.456.789-09)")
            for achado in CNPJ.findall(linha):
                if achado not in DOCUMENTOS_DE_EXEMPLO and cnpj_valido(achado):
                    self.falha(local, "CNPJ válido (use 11.222.333/0001-81)")
            minuscula = linha.lower()
            for valor in self.privados:
                if valor in minuscula:
                    self.falha(local, "dado pessoal real (lista privada)")

    def email(self, email: str, papel: str, onde: str) -> None:
        email = email.strip().lower()
        if email in EMAILS_DE_AUTOR_ACEITOS or email.endswith(SUFIXO_NOREPLY):
            return
        self.falha(onde, f"e-mail do {papel} não é o noreply do GitHub ({email or 'vazio'})")

    def licenca(self, conteudo: str | None, onde: str) -> None:
        if conteudo is None:
            self.falha(onde, "LICENSE removida: o código é proprietário e precisa dela")
        elif FRASE_DA_LICENCA not in conteudo:
            self.falha(onde, f"LICENSE sem \"{FRASE_DA_LICENCA}\": não troque por licença aberta")

    def encerrar(self, contexto: str) -> int:
        if not self.problemas:
            return 0
        vistos = list(dict.fromkeys(self.problemas))
        print(f"\n✖ Integridade do repositório público: {contexto} bloqueado.\n", file=sys.stderr)
        for p in vistos[:60]:
            print(p, file=sys.stderr)
        if len(vistos) > 60:
            print(f"  … e mais {len(vistos) - 60}.", file=sys.stderr)
        print("\nRegras em docs/integridade.md. Tire o dado ou o arquivo e tente de novo.\n",
              file=sys.stderr)
        return 1


def _binario(dados: bytes) -> bool:
    return b"\0" in dados[:8000]


def modo_staged(r: Relatorio) -> None:
    r.email(git("config", "user.email"), "autor configurado (git config user.email)", "identidade")
    saida = git("diff", "--cached", "--name-status", "--no-renames", "-z")
    partes = saida.split("\0")
    for estado, caminho in zip(partes[0::2], partes[1::2]):
        if not caminho:
            continue
        if caminho == "LICENSE":
            r.licenca(None if estado == "D" else git("show", ":LICENSE"), "LICENSE")
        if estado == "D":
            continue
        r.caminho(caminho, caminho)
        dados = subprocess.run(["git", "show", f":{caminho}"], capture_output=True, check=True).stdout
        if not _binario(dados):
            r.texto(dados.decode("utf-8", errors="replace"), caminho)


def modo_commits(r: Relatorio, faixa: list[str]) -> int:
    if not faixa:
        return 0
    cabecalhos = git("log", "--format=%H%x1f%ae%x1f%ce%x1f%B%x1e", *faixa)
    total = 0
    for bloco in cabecalhos.split("\x1e"):
        bloco = bloco.strip("\n")
        if not bloco:
            continue
        sha, autor, committer, mensagem = bloco.split("\x1f", 3)
        total += 1
        curto = sha[:8]
        r.email(autor, "autor", f"commit {curto}")
        r.email(committer, "committer", f"commit {curto}")
        r.texto(mensagem, f"mensagem do commit {curto}")
    caminhos = git("log", "--format=%x1e%h", "--name-only", "--diff-filter=ACMRT", "--no-renames", *faixa)
    for bloco in caminhos.split("\x1e"):
        linhas = [l for l in bloco.splitlines() if l.strip()]
        if not linhas:
            continue
        for caminho in linhas[1:]:
            r.caminho(caminho, f"commit {linhas[0]}")
    patch = git("log", "--format=%x1e%h", "-p", "--unified=0", "--no-color", "--no-renames",
                "--no-ext-diff", *faixa)
    commit, arquivo, acrescimos = "?", "?", []

    def descarregar() -> None:
        if acrescimos:
            r.texto("\n".join(acrescimos), f"commit {commit} {arquivo}")
            acrescimos.clear()

    for linha in patch.splitlines():
        if linha.startswith("\x1e"):
            descarregar()
            commit = linha[1:]
        elif linha.startswith("+++ "):
            descarregar()
            arquivo = linha[6:] if linha.startswith("+++ b/") else linha[4:]
        elif linha.startswith("+") and not linha.startswith("+++"):
            acrescimos.append(linha[1:])
    descarregar()
    for sha in git("rev-list", *faixa).split():
        conteudo = subprocess.run(["git", "show", f"{sha}:LICENSE"], capture_output=True)
        if conteudo.returncode == 0:
            r.licenca(conteudo.stdout.decode("utf-8", "replace"), f"commit {sha[:8]} LICENSE")
            break
    return total


def modo_pre_push(r: Relatorio, remoto: str) -> None:
    permitir_force = os.environ.get("INTEGRIDADE_FORCE") == "1"
    for linha in sys.stdin.read().splitlines():
        partes = linha.split()
        if len(partes) != 4:
            continue
        _ref_local, sha_local, ref_remota, sha_remota = partes
        ramo = ref_remota.removeprefix("refs/heads/")
        if sha_local == ZERO:
            if ramo == "main":
                r.falha(ref_remota, "apagar a main no GitHub é proibido")
            continue
        if sha_remota == ZERO:
            faixa = [sha_local, "--not", f"--remotes={remoto}"]
        else:
            conhecido = subprocess.run(["git", "cat-file", "-e", sha_remota], capture_output=True)
            ancestral = conhecido.returncode == 0 and subprocess.run(
                ["git", "merge-base", "--is-ancestor", sha_remota, sha_local],
                capture_output=True).returncode == 0
            if not ancestral and not permitir_force:
                r.falha(ref_remota, "force-push reescreve o histórico limpo; é proibido "
                        "(só com INTEGRIDADE_FORCE=1, por decisão humana)")
                continue
            faixa = [f"{sha_remota}..{sha_local}"] if ancestral else [sha_local, "--not", f"--remotes={remoto}"]
        modo_commits(r, faixa)


def modo_arvore(r: Relatorio) -> None:
    raiz = Path(git("rev-parse", "--show-toplevel").strip())
    arquivos = [c for c in git("ls-files", "-z").split("\0") if c]
    for caminho in arquivos:
        r.caminho(caminho, caminho)
        alvo = raiz / caminho
        if not alvo.is_file():
            continue
        dados = alvo.read_bytes()
        if not _binario(dados):
            r.texto(dados.decode("utf-8", errors="replace"), caminho)
    licenca = raiz / "LICENSE"
    r.licenca(licenca.read_text(encoding="utf-8") if licenca.is_file() else None, "LICENSE")
    print(f"Árvore verificada: {len(arquivos)} arquivos.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    grupo = ap.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--staged", action="store_true")
    grupo.add_argument("--mensagem", metavar="ARQ")
    grupo.add_argument("--pre-push", metavar="REMOTO")
    grupo.add_argument("--commits", metavar="FAIXA", nargs=argparse.REMAINDER)
    grupo.add_argument("--arvore", action="store_true")
    a = ap.parse_args()
    r = Relatorio()
    if a.staged:
        modo_staged(r)
        return r.encerrar("commit")
    if a.mensagem:
        texto = Path(a.mensagem).read_text(encoding="utf-8")
        r.texto("\n".join(l for l in texto.splitlines() if not l.startswith("#")), "mensagem do commit")
        return r.encerrar("commit")
    if a.pre_push:
        modo_pre_push(r, a.pre_push)
        return r.encerrar("push")
    if a.commits:
        total = modo_commits(r, a.commits)
        print(f"Commits verificados: {total}.")
        return r.encerrar("histórico")
    modo_arvore(r)
    return r.encerrar("árvore")


if __name__ == "__main__":
    sys.exit(main())
