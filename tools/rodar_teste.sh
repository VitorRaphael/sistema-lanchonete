#!/usr/bin/env bash
# Abre o PDV no AMBIENTE DE TESTE (~/.sistema_lanchonete_teste), e não no banco de trabalho.
#
# Preparo (uma vez):  python tools/ambiente_de_teste.py --nuvem
# Uso:                bash tools/rodar_teste.sh
#
# A variável SISTEMA_LANCHONETE_DB faz o PDV usar TUDO daquela pasta: o banco, as fotos, os
# cupons de teste e a pasta `nuvem/` (nuvem.json e credencial.json). O banco de trabalho
# (~/.sistema_lanchonete) não é tocado.
set -euo pipefail

PASTA="${PASTA_DE_TESTE:-$HOME/.sistema_lanchonete_teste}"
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ ! -f "$PASTA/sistema_lanchonete.db" ]]; then
  echo "O ambiente de teste ainda não existe. Rode antes:  python tools/ambiente_de_teste.py --nuvem" >&2
  exit 1
fi
if pgrep -f "bin/sistema-lanchonete" >/dev/null; then
  echo "Já existe um PDV aberto. Feche-o antes de abrir o de teste (dois PDVs ao mesmo tempo confundem)." >&2
  exit 1
fi

cd "$RAIZ"
# shellcheck disable=SC1091
source .venv/bin/activate
export SISTEMA_LANCHONETE_DB="$PASTA/sistema_lanchonete.db"
# Só no teste: sobe o ano de histórico em minutos, e não em horas.
export GESTOR_DIAS_ANTIGOS_POR_CICLO="${GESTOR_DIAS_ANTIGOS_POR_CICLO:-60}"
export GESTOR_LOTE_DO_ESPELHO="${GESTOR_LOTE_DO_ESPELHO:-300}"
echo "PDV de TESTE aberto em: $PASTA"
exec sistema-lanchonete
