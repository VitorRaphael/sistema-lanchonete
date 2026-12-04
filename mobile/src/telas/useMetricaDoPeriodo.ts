/**
 * Lê UM documento de `metricas` (`dia-…`, `semana-AAAA-Www` ou `mes-AAAA-MM`) — Fase D, 2026-11-22.
 *
 * É o que as telas navegáveis leem em vez de somar documentos de dia: o PDV já publicou o
 * período pronto. Documento ausente é `doc: null` ("sem dados"), nunca zero; falha de leitura
 * vira estado, não exceção.
 */

import { useEffect, useState } from 'react';

import type { MetricasDoDia } from '../dono/metricas';

export type CarregarMetrica = (id: string) => Promise<MetricasDoDia | null>;

export type MetricaDoPeriodo =
  | { nome: 'carregando' }
  | { nome: 'erro'; mensagem: string }
  | { nome: 'pronto'; doc: MetricasDoDia | null };

export function useMetricaDoPeriodo(carregar: CarregarMetrica | null, id: string, versao = 0): MetricaDoPeriodo {
  const [estado, setEstado] = useState<{ chave: string; resultado: MetricaDoPeriodo }>({
    chave: '',
    resultado: { nome: 'carregando' },
  });
  const chave = `${id}|${versao}`;

  useEffect(() => {
    if (carregar === null) return;
    let ativo = true;
    carregar(id)
      .then((doc) => ativo && setEstado({ chave, resultado: { nome: 'pronto', doc } }))
      .catch(() => ativo && setEstado({ chave, resultado: { nome: 'erro', mensagem: 'Não foi possível ler este período agora.' } }));
    return () => {
      ativo = false;
    };
    // `chave` já carrega o id e a versão.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [carregar, chave]);

  if (carregar === null) return { nome: 'erro', mensagem: 'Esta conta ainda não está ligada a uma loja.' };
  // Enquanto o período novo carrega, o resultado antigo é de OUTRO período: não o mostre.
  return estado.chave === chave ? estado.resultado : { nome: 'carregando' };
}
