/**
 * A chave do "Bater pedidos": como o app do dono chega ao caixa da loja sem QR.
 *
 * O Núcleo publica no Firestore (`restaurantes/{id}/rede/local`) o endereço do
 * servidor local e o token do papel `dono`; só a conta do dono lê. O app guarda
 * o que leu e só volta à nuvem quando o caixa recusa a chave (token trocado) ou
 * não responde no endereço guardado (o roteador trocou o IP). A venda continua
 * indo pela Wi-Fi: a nuvem só entrega a chave. Ver o contrato, "Papel dono".
 *
 * `conectarNaLoja` é a regra, sem Firebase nem SecureStore: quem chama injeta
 * as três peças, e o teste também.
 */

import { Firestore, doc, getDoc } from 'firebase/firestore';

import * as SecureStore from '../cofre';
import { Conexao, FalhaDoNucleo } from '../nucleo';
import { ehEnderecoDaRedeDaLoja } from '../pareamento';

const CHAVE_URL = 'dono_rede_url';
const CHAVE_TOKEN = 'dono_rede_token';

/** O documento da nuvem → conexão, ou `null` se torto ou fora da rede privada (mesma trava do QR). */
export function lerChaveDaRede(dados: unknown): Conexao | null {
  if (typeof dados !== 'object' || dados === null) return null;
  const { url, token } = dados as Record<string, unknown>;
  if (typeof url !== 'string' || typeof token !== 'string' || token.length === 0) return null;
  return ehEnderecoDaRedeDaLoja(url) ? { url, token } : null;
}

export async function chaveDaNuvem(banco: Firestore, restauranteId: string): Promise<Conexao | null> {
  const lido = await getDoc(doc(banco, `restaurantes/${restauranteId}/rede/local`));
  return lido.exists() ? lerChaveDaRede(lido.data()) : null;
}

export async function chaveGuardada(): Promise<Conexao | null> {
  const [url, token] = await Promise.all([
    SecureStore.getItemAsync(CHAVE_URL),
    SecureStore.getItemAsync(CHAVE_TOKEN),
  ]);
  return url && token ? { url, token } : null;
}

export async function guardarChave(conexao: Conexao): Promise<void> {
  await SecureStore.setItemAsync(CHAVE_URL, conexao.url);
  await SecureStore.setItemAsync(CHAVE_TOKEN, conexao.token);
}

export async function esquecerChave(): Promise<void> {
  await SecureStore.deleteItemAsync(CHAVE_URL);
  await SecureStore.deleteItemAsync(CHAVE_TOKEN);
}

export type Conectado =
  | { ok: true; conexao: Conexao }
  | {
      ok: false;
      /** `fora_da_rede`: há chave, mas o caixa não respondeu. `sem_chave`: o PDV ainda não publicou. */
      motivo: 'fora_da_rede' | 'sem_chave' | 'app_velho';
      mensagem: string;
    };

export type PecasDaConexao = {
  guardada: () => Promise<Conexao | null>;
  /** Lê a chave publicada; levanta se não deu para ler a nuvem (sem internet). */
  daNuvem: () => Promise<Conexao | null>;
  guardar: (conexao: Conexao) => Promise<void>;
  /** Uma chamada que exige token (ex.: `mesas`). Levanta `FalhaDoNucleo` se não passou. */
  testar: (conexao: Conexao) => Promise<unknown>;
};

export const MENSAGEM_FORA_DA_REDE =
  'Você não está na rede da loja. Conecte o celular na Wi-Fi da lanchonete, com o caixa aberto, e tente de novo.';
export const MENSAGEM_SEM_CHAVE =
  'O caixa ainda não enviou a chave da loja. Abra o PDV com internet uma vez e tente de novo em alguns minutos.';

type Tentativa = 'ok' | 'recusou' | 'sem_resposta' | 'app_velho';

async function tentar(pecas: PecasDaConexao, conexao: Conexao): Promise<Tentativa> {
  try {
    await pecas.testar(conexao);
    return 'ok';
  } catch (falha) {
    if (falha instanceof FalhaDoNucleo) {
      if (falha.codigo === 'TOKEN') return 'recusou';
      if (falha.codigo === 'APP_VELHO') return 'app_velho';
      if (falha.codigo === 'SEM_REDE') return 'sem_resposta';
      // Qualquer outra resposta veio DO caixa: a chave serve.
      return 'ok';
    }
    return 'sem_resposta';
  }
}

const APP_VELHO: Conectado = {
  ok: false,
  motivo: 'app_velho',
  mensagem: 'O caixa da loja está numa versão mais nova. Atualize o aplicativo.',
};

export async function conectarNaLoja(pecas: PecasDaConexao): Promise<Conectado> {
  const guardada = await pecas.guardada();
  let semResposta = false;
  if (guardada) {
    const resultado = await tentar(pecas, guardada);
    if (resultado === 'ok') return { ok: true, conexao: guardada };
    if (resultado === 'app_velho') return APP_VELHO;
    semResposta = resultado === 'sem_resposta';
  }

  let daNuvem: Conexao | null = null;
  try {
    daNuvem = await pecas.daNuvem();
  } catch {
    // Sem internet: vale o que se sabe da chave guardada.
  }

  const nova =
    daNuvem && (!guardada || daNuvem.url !== guardada.url || daNuvem.token !== guardada.token);
  if (daNuvem && nova) {
    const resultado = await tentar(pecas, daNuvem);
    if (resultado === 'ok') {
      await pecas.guardar(daNuvem);
      return { ok: true, conexao: daNuvem };
    }
    if (resultado === 'app_velho') return APP_VELHO;
    semResposta = semResposta || resultado === 'sem_resposta';
  }

  if (!guardada && !daNuvem) return { ok: false, motivo: 'sem_chave', mensagem: MENSAGEM_SEM_CHAVE };
  if (semResposta) return { ok: false, motivo: 'fora_da_rede', mensagem: MENSAGEM_FORA_DA_REDE };
  // O caixa respondeu, mas recusou a chave e a nuvem não tem outra (ainda).
  return { ok: false, motivo: 'sem_chave', mensagem: MENSAGEM_SEM_CHAVE };
}
