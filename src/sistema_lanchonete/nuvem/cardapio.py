"""As fotos do cardápio para os apps (dono e atendente).

O dono já cadastrou a foto de cada produto no PDV; ninguém a envia de novo pelo
celular. O espelho lê a miniatura que o PDV já guarda (120x120, JPEG, uns 6 KB),
junta ao **nome do produto** e publica em partes: `cardapio/fotos-1`, `fotos-2`…
O app do dono acha a foto de um item pelo nome (os rankings só trazem o nome).

Em partes porque um documento do Firestore tem 1 MiB e o cardápio inteiro, em
base64, passa disso. Cada parte leva `POR_PARTE` fotos e diz quantas partes
existem, então o app sabe quando terminou — e uma parte sobrando de uma publicação
antiga (o cardápio encolheu) é ignorada.
"""

from __future__ import annotations

import base64
import re
import unicodedata
from datetime import datetime
from pathlib import Path

TIPO = "CARDAPIO_FOTOS"
POR_PARTE = 40


def nome_do_arquivo(nome: str, produto_id: int, usados: set[str]) -> str:
    """O nome do produto como nome de arquivo: `Coca Cola Lata` → `Coca_Cola_Lata.jpg`.

    Sem acento e sem símbolo, para servir em qualquer sistema de arquivos. Se dois produtos
    chegarem ao mesmo nome, o segundo leva o id (`Coca_Cola_Lata-12.jpg`): o nome do arquivo
    nunca é ambíguo. `usados` é o conjunto dos nomes já distribuídos nesta rodada.
    """
    base = unicodedata.normalize("NFD", nome).encode("ascii", "ignore").decode()
    base = re.sub(r"[^A-Za-z0-9]+", "_", base).strip("_") or "produto"
    arquivo = f"{base}.jpg"
    if arquivo.casefold() in usados:
        arquivo = f"{base}-{produto_id}.jpg"
    usados.add(arquivo.casefold())
    return arquivo


def id_da_parte(numero: int) -> str:
    return f"fotos-{numero}"


def foto_em_base64(caminho: Path) -> str | None:
    """O arquivo como texto, ou `None` se sumiu/ilegível (a foto só deixa de aparecer)."""
    try:
        return base64.b64encode(caminho.read_bytes()).decode("ascii")
    except OSError:
        return None


def montar_partes(fotos: list[dict], gerado_em: datetime) -> list[tuple[str, dict]]:
    """`fotos`: produto_id, nome, categoria, foto (base64). Devolve (id do documento, documento)."""
    fotos = sorted(fotos, key=lambda f: (f["nome"].casefold(), f["produto_id"]))
    blocos = [fotos[i : i + POR_PARTE] for i in range(0, len(fotos), POR_PARTE)] or [[]]
    usados: set[str] = set()
    arquivos = {f["produto_id"]: nome_do_arquivo(f["nome"], f["produto_id"], usados) for f in fotos}
    return [
        (
            id_da_parte(n),
            {
                "tipo": TIPO,
                "gerado_em": gerado_em.isoformat(timespec="seconds"),
                "parte": n,
                "partes": len(blocos),
                "produtos": [
                    {
                        "produto_id": f["produto_id"],
                        "nome": f["nome"],
                        "categoria": f["categoria"],
                        "arquivo": arquivos[f["produto_id"]],
                        "foto": f["foto"],
                    }
                    for f in bloco
                ],
            },
        )
        for n, bloco in enumerate(blocos, start=1)
    ]
