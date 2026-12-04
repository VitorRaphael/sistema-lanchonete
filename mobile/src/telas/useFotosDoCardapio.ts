/**
 * As miniaturas dos produtos para as telas da conta. Enfeite: falhou, fica o
 * quadrado liso (o mesmo que o PedidoTela faz). Guardadas por PDV: voltar à
 * conta várias vezes no turno não rebaixa ~100 fotos a cada vez.
 */

import { useEffect, useState } from 'react';

import { Conexao, fotosDoCardapio } from '../nucleo';

const guardadas = new Map<string, Record<string, string>>();

export function useFotosDoCardapio(conexao: Conexao): Record<string, string> {
  const [fotos, setFotos] = useState<Record<string, string>>(guardadas.get(conexao.url) ?? {});

  useEffect(() => {
    let vivo = true;
    if (guardadas.has(conexao.url)) return;
    fotosDoCardapio(conexao)
      .then((r) => {
        guardadas.set(conexao.url, r.fotos);
        if (vivo) setFotos(r.fotos);
      })
      .catch(() => undefined);
    return () => {
      vivo = false;
    };
  }, [conexao]);

  return fotos;
}
