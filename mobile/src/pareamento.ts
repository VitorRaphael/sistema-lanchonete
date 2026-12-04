/**
 * O pareamento: ler o QR, guardar o segredo, esquecer o segredo.
 *
 * O QR que a tela de Configurações do PDV mostra é uma URL de esquema próprio:
 *
 *     sistemalanchonete://parear?v=1&papel=totem&url=http://192.168.0.12:8000&token=<token>
 *
 * **Por que a leitura é escrita à mão e não com `new URL()`.** O `URL` do
 * JavaScript Core do React Native não desmonta esquema desconhecido do mesmo
 * jeito em toda plataforma, e `searchParams` chega a não existir dependendo do
 * motor. Uma falha dessas aparece no celular do garçom e em lugar nenhum
 * antes; a leitura por expressão regular é chata e é previsível.
 *
 * O que fica guardado no aparelho (`expo-secure-store`, que no Android é o
 * Keystore e no iOS o Keychain) são três coisas: o endereço, o token e a Senha
 * de Login da loja. A senha ficar aqui foi decisão do Vitor — ela é da LOJA e
 * não de uma pessoa, e quem tem o celular pareado já consegue lançar pedido de
 * qualquer jeito, então pedir os quatro dígitos a cada comanda cobraria do
 * garçom no meio do atendimento sem proteger nada a mais.
 *
 * Desde a B2.2 mora aqui também **quem está atendendo** (id e nome do
 * funcionário escolhido depois de parear), e vive o mesmo tempo que o
 * pareamento: `esquecer` (desparear, token caído) e `guardar` (parear de novo,
 * talvez com outro caixa e outra equipe) apagam a escolha.
 */

import * as SecureStore from './cofre';

import { Conexao } from './nucleo';

const CHAVE_URL = 'nucleo_url';
const CHAVE_TOKEN = 'nucleo_token';
const CHAVE_SENHA = 'nucleo_senha';
const CHAVE_ATENDENTE = 'atendente_escolhido';

export type PapelDePareamento = 'atendente' | 'totem';

export type Pareamento = Conexao & { papel: PapelDePareamento };

/**
 * O que o QR carrega. `null` quando o que foi lido não é um QR deste sistema,
 * ou quando é, mas o endereço não é de um caixa na rede do food truck
 * (`ehEnderecoDaRedeDaLoja`): um QR falso colado na mesa apontaria o app para
 * outro servidor, e a senha de cancelamento digitada no app iria para lá.
 */
export function lerQr(conteudo: string): Pareamento | null {
  const lido = lerQrSemConferirEndereco(conteudo);
  return lido && ehEnderecoDaRedeDaLoja(lido.url) ? lido : null;
}

/** O QR é deste sistema, mas aponta para fora da rede da loja. A tela usa para dizer o porquê. */
export function apontaParaForaDaRede(conteudo: string): boolean {
  const lido = lerQrSemConferirEndereco(conteudo);
  return lido !== null && !ehEnderecoDaRedeDaLoja(lido.url);
}

/**
 * `http://` com IPv4 privado (10/8, 172.16/12, 192.168/16) e porta opcional, sem
 * caminho — o mesmo critério de rede privada de `servidor.ip_da_maquina()` no
 * PDV, que é quem monta o endereço do QR. Domínio, IP público, `localhost`,
 * `127.0.0.1` e `https` não são o caixa da lanchonete.
 */
export function ehEnderecoDaRedeDaLoja(url: string): boolean {
  const partes = /^http:\/\/(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?::(\d{1,5}))?$/i.exec(url);
  if (!partes) return false;
  const [a, b, c, d] = partes.slice(1, 5).map(Number);
  if ([a, b, c, d].some((octeto) => octeto > 255)) return false;
  if (partes[5] !== undefined && (Number(partes[5]) < 1 || Number(partes[5]) > 65535)) return false;
  return a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168);
}

function lerQrSemConferirEndereco(conteudo: string): Pareamento | null {
  if (!conteudo.startsWith('sistemalanchonete://parear')) return null;

  const url = decodeURIComponent(conteudo.match(/[?&]url=([^&]+)/)?.[1] ?? '');
  const token = decodeURIComponent(conteudo.match(/[?&]token=([^&]+)/)?.[1] ?? '');
  if (!url || !token) return null;

  const papelMatch = conteudo.match(/[?&]papel=([^&]+)/);
  // Na lanchonete só o totem pareia pela rede da loja (não há garçom): um QR
  // sem `papel=totem` não é deste sistema.
  if (!papelMatch || decodeURIComponent(papelMatch[1]) !== 'totem') return null;
  const papel: PapelDePareamento = 'totem';

  // A versão do QR não é conferida aqui de propósito: quem diz se o app
  // entende este PDV é a `versao_contrato` de toda resposta, que é uma verdade
  // só e vale para as quatro rotas. Conferir nos dois lugares abriria a porta
  // para eles discordarem.
  return { url: semBarraNoFim(url), token, papel };
}

/** `http://ip:porta/` e `http://ip:porta` têm que virar a mesma coisa — as
 * rotas são montadas com `${url}/api/v1/...` e a barra dupla dá 404. */
function semBarraNoFim(url: string): string {
  return url.replace(/\/+$/, '');
}

/**
 * O endereço digitado à mão, quando a câmera não é uma opção. `null` se vazio
 * ou se não for um caixa na rede do food truck (`ehEnderecoDaRedeDaLoja`).
 */
export function lerEnderecoDigitado(texto: string): string | null {
  const limpo = texto.trim();
  if (!limpo) return null;
  // Sem esquema, assume `http://`: ninguém digita "http://" de propósito, e o
  // contrato não tem TLS (rede fechada do food truck).
  const comEsquema = /^https?:\/\//i.test(limpo) ? limpo : `http://${limpo}`;
  // Porta ausente vira a do contrato, que é o caso comum.
  const comPorta = /:\d+$/.test(semBarraNoFim(comEsquema))
    ? comEsquema
    : `${semBarraNoFim(comEsquema)}:8000`;
  const endereco = semBarraNoFim(comPorta);
  return ehEnderecoDaRedeDaLoja(endereco) ? endereco : null;
}

export type Credenciais = {
  conexao: Conexao;
  papel?: PapelDePareamento;
};

export async function guardar(credenciais: Credenciais): Promise<void> {
  // Pareamento novo pode ser outro caixa, com outra equipe: quem atendia antes
  // não vale aqui, e o App pergunta de novo.
  await SecureStore.deleteItemAsync(CHAVE_ATENDENTE);
  await SecureStore.setItemAsync(CHAVE_URL, credenciais.conexao.url);
  await SecureStore.setItemAsync(CHAVE_TOKEN, credenciais.conexao.token);
}

/** O que está guardado, ou `null` se este aparelho nunca pareou. */
export async function recuperar(): Promise<Credenciais | null> {
  const [url, token] = await Promise.all([
    SecureStore.getItemAsync(CHAVE_URL),
    SecureStore.getItemAsync(CHAVE_TOKEN),
  ]);
  // Os dois ou nenhum. Aparelho pareado antes de 2026-11-03 ainda tem a senha
  // guardada: ela é ignorada aqui e apagada em `esquecer`.
  if (!url || !token) return null;
  return { conexao: { url, token } };
}

export async function esquecer(): Promise<void> {
  await Promise.all([
    SecureStore.deleteItemAsync(CHAVE_URL),
    SecureStore.deleteItemAsync(CHAVE_TOKEN),
    SecureStore.deleteItemAsync(CHAVE_SENHA),
    SecureStore.deleteItemAsync(CHAVE_ATENDENTE),
  ]);
}

/** Quem está atendendo neste aparelho: o funcionário que o garçom tocou na lista. */
export type AtendenteEscolhido = { id: number; nome: string };

export async function guardarAtendente(atendente: AtendenteEscolhido): Promise<void> {
  await SecureStore.setItemAsync(
    CHAVE_ATENDENTE,
    JSON.stringify({ id: atendente.id, nome: atendente.nome }),
  );
}

/**
 * A escolha guardada, ou `null` se este aparelho ainda não escolheu (inclusive
 * o que pareou antes da B2.2). O que estiver na gaveta sem a forma certa vira
 * `null`: o App pergunta de novo em vez de mandar pedido com um id inventado.
 */
export async function atendenteGuardado(): Promise<AtendenteEscolhido | null> {
  const bruto = await SecureStore.getItemAsync(CHAVE_ATENDENTE);
  if (!bruto) return null;
  try {
    const lido = JSON.parse(bruto) as Partial<AtendenteEscolhido> | null;
    if (lido && Number.isInteger(lido.id) && typeof lido.nome === 'string' && lido.nome) {
      return { id: lido.id as number, nome: lido.nome };
    }
  } catch {
    // Texto que não é JSON: cai no `null` abaixo.
  }
  return null;
}

/** Esquece só a escolha, mantendo o pareamento (o Núcleo recusou quem estava guardado). */
export async function esquecerAtendente(): Promise<void> {
  await SecureStore.deleteItemAsync(CHAVE_ATENDENTE);
}
