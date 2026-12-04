/**
 * Os Avisos do dono como estado de tela: a lista lida da nuvem + o que o
 * celular lembra (visto, apagado, filtro). Mora na casca, e não na tela de
 * Avisos, porque a contagem de não vistos aparece na barra de baixo.
 */

import { useCallback, useEffect, useState } from 'react';

import {
  Aviso,
  ESTADO_INICIAL,
  EstadoDosAvisos,
  gravarEstado,
  lerEstado,
  naoVistos,
} from '../dono/avisos';
import { mensagemDoErroDaNuvem } from '../dono/nuvem';

export type CarregarAvisos = () => Promise<Aviso[]>;

export type EstadoDaTelaDeAvisos = {
  avisos: Aviso[] | null;
  estado: EstadoDosAvisos;
  erro: string | null;
  carregando: boolean;
  naoVistos: number;
  recarregar: () => Promise<void>;
  /** Muda o que o celular lembra e grava. */
  mudar: (mudanca: (atual: EstadoDosAvisos) => EstadoDosAvisos) => void;
};

export function useAvisos(restauranteId: string | null, carregar: CarregarAvisos | null): EstadoDaTelaDeAvisos {
  const [avisos, setAvisos] = useState<Aviso[] | null>(null);
  const [estado, setEstado] = useState<EstadoDosAvisos>(ESTADO_INICIAL);
  const [erro, setErro] = useState<string | null>(null);
  const [carregando, setCarregando] = useState(carregar !== null);

  useEffect(() => {
    if (restauranteId === null) return;
    let ativo = true;
    void lerEstado(restauranteId).then((lido) => {
      if (ativo) setEstado(lido);
    });
    return () => {
      ativo = false;
    };
  }, [restauranteId]);

  const recarregar = useCallback(async () => {
    if (carregar === null) return;
    setCarregando(true);
    try {
      setAvisos(await carregar());
      setErro(null);
    } catch (falha) {
      setErro(mensagemDoErroDaNuvem(falha));
    } finally {
      setCarregando(false);
    }
  }, [carregar]);

  useEffect(() => {
    if (carregar === null) return;
    let ativo = true;
    carregar()
      .then((lidos) => {
        if (!ativo) return;
        setAvisos(lidos);
        setErro(null);
      })
      .catch((falha) => {
        if (ativo) setErro(mensagemDoErroDaNuvem(falha));
      })
      .finally(() => {
        if (ativo) setCarregando(false);
      });
    return () => {
      ativo = false;
    };
  }, [carregar]);

  const mudar = useCallback(
    (mudanca: (atual: EstadoDosAvisos) => EstadoDosAvisos) => {
      setEstado((atual) => {
        const novo = mudanca(atual);
        if (restauranteId !== null) void gravarEstado(restauranteId, novo);
        return novo;
      });
    },
    [restauranteId],
  );

  return {
    avisos,
    estado,
    erro,
    carregando,
    naoVistos: avisos ? naoVistos(avisos, estado) : 0,
    recarregar,
    mudar,
  };
}
