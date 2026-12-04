/**
 * Carrega os documentos `dia-AAAA-MM-DD` de um mês, uma vez por mês visitado.
 * Mês fechado não muda, então fica em cache enquanto a tela existe; o mês
 * corrente é sempre relido ao montar. Falha de leitura vira estado, não exceção.
 */

import { useEffect, useRef, useState } from 'react';

import type { MetricasDoDia } from '../dono/metricas';
import { diasAteHoje, mesDeHoje } from '../dono/periodos';

export type CarregarDias = (dias: string[]) => Promise<Record<string, MetricasDoDia | null>>;

export type DiasDoMes =
  | { nome: 'carregando' }
  | { nome: 'erro'; mensagem: string }
  | { nome: 'pronto'; docs: Record<string, MetricasDoDia | null> };

export function useDiasDoMes(carregar: CarregarDias | null, mes: string, hoje: Date, versao = 0): DiasDoMes {
  const cache = useRef(new Map<string, Record<string, MetricasDoDia | null>>());
  const [estado, setEstado] = useState<{ chave: string; resultado: DiasDoMes }>({
    chave: '',
    resultado: { nome: 'carregando' },
  });
  const chave = `${mes}|${versao}`;

  useEffect(() => {
    let cancelado = false;
    const guardado = cache.current.get(chave);
    if (guardado && mes < mesDeHoje(hoje)) {
      setEstado({ chave, resultado: { nome: 'pronto', docs: guardado } });
      return;
    }
    if (carregar === null) return;
    carregar(diasAteHoje(mes, hoje))
      .then((docs) => {
        cache.current.set(chave, docs);
        if (!cancelado) setEstado({ chave, resultado: { nome: 'pronto', docs } });
      })
      .catch(() => {
        if (!cancelado) setEstado({ chave, resultado: { nome: 'erro', mensagem: 'Não foi possível ler os dias deste mês agora.' } });
      });
    return () => {
      cancelado = true;
    };
    // `hoje` é fixo durante a vida da tela; entra só pelo mês e pela versão.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [carregar, chave]);

  // Enquanto o mês novo carrega, o resultado antigo é de OUTRO mês: não o mostre.
  if (carregar === null) return { nome: 'erro', mensagem: 'Esta conta ainda não está ligada a uma loja.' };
  return estado.chave === chave ? estado.resultado : { nome: 'carregando' };
}
