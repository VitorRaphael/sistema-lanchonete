/**
 * A senha do app do dono — 4 ou 6 dígitos, cadastrada na primeira vez que ele entra.
 *
 * Decisão do Vitor (2026-10-31): em vez de reaproveitar a senha do PDV (que só
 * existe lá, como resumo), o dono cria uma senha NUMÉRICA do próprio app. Ela é
 * pedida ao abrir o app e de novo ao confirmar uma quitação de consumo, que é
 * dinheiro saindo da cobrança.
 *
 * **O que ela protege, e o que não.** Protege contra quem pega o celular já com o
 * app logado: sem a senha, não abre nem quita. NÃO protege contra quem consegue
 * extrair o armazenamento seguro do aparelho: 4 dígitos têm só 10 mil combinações,
 * e nenhum resumo muda isso. A defesa real é o Keystore (o dado nem sai do
 * aparelho) e a **trava por tentativas** daqui.
 *
 * **Nunca guarda a senha.** Só um resumo com sal (SHA-256 repetido), no cofre do
 * aparelho (`expo-secure-store`), por conta Firebase — duas contas no mesmo celular
 * não dividem senha. "Esqueci a senha" é sair da conta e entrar de novo com a
 * senha do Firebase: o resumo é apagado e uma nova é cadastrada.
 *
 * Tudo que toca o celular (cofre, sorteio do sal, SHA-256, relógio) entra por
 * `Dependencias`, e é por isso que a regra inteira é testada sem celular.
 */

import * as Crypto from 'expo-crypto';

import * as cofre from '../cofre';

export const TAMANHOS_VALIDOS = [4, 6] as const;
/** Erros seguidos antes da primeira trava. */
export const TENTATIVAS_ANTES_DA_TRAVA = 5;
const TRAVA_INICIAL_SEGUNDOS = 30;
const TRAVA_MAXIMA_SEGUNDOS = 15 * 60;
/** Voltas do SHA-256: encarece cada palpite de quem tem o armazenamento. Não medido no aparelho. */
export const RODADAS = 500;

export type Dependencias = {
  ler: (chave: string) => Promise<string | null>;
  gravar: (chave: string, valor: string) => Promise<void>;
  apagar: (chave: string) => Promise<void>;
  /** Um sal novo (texto hexadecimal). */
  sal: () => Promise<string>;
  /** SHA-256 em hexadecimal. */
  sha256: (texto: string) => Promise<string>;
  /** Milissegundos desde 1970. */
  agora: () => number;
};

function paraHex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

export const dependenciasDoAparelho: Dependencias = {
  ler: cofre.getItemAsync,
  gravar: cofre.setItemAsync,
  apagar: cofre.deleteItemAsync,
  sal: async () => paraHex(await Crypto.getRandomBytesAsync(16)),
  sha256: (texto) => Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256, texto),
  agora: () => Date.now(),
};

// ---------------------------------------------------------------------------
// Regras puras
// ---------------------------------------------------------------------------

/** `null` se a senha serve; senão, a frase que o dono lê. */
export function recusaDoFormato(senha: string): string | null {
  if (!/^\d+$/.test(senha) || !TAMANHOS_VALIDOS.some((t) => t === senha.length)) {
    return 'Use 4 ou 6 dígitos, só números.';
  }
  if (/^(\d)\1+$/.test(senha)) return 'Evite o mesmo número repetido. Escolha outra senha.';
  if ('0123456789'.includes(senha) || '9876543210'.includes(senha)) {
    return 'Evite uma sequência como 1234. Escolha outra senha.';
  }
  return null;
}

/** Quanto tempo a conta fica travada depois de `falhas` erros seguidos (0 = livre). */
export function segundosDeTrava(falhas: number): number {
  if (falhas < TENTATIVAS_ANTES_DA_TRAVA) return 0;
  const dobras = falhas - TENTATIVAS_ANTES_DA_TRAVA;
  return Math.min(TRAVA_MAXIMA_SEGUNDOS, TRAVA_INICIAL_SEGUNDOS * 2 ** dobras);
}

/** `"4 min 30 s"`, `"45 s"`: o tempo da trava em palavras. */
export function textoDaTrava(segundos: number): string {
  if (segundos < 60) return `${segundos} s`;
  const minutos = Math.floor(segundos / 60);
  const resto = segundos % 60;
  return resto === 0 ? `${minutos} min` : `${minutos} min ${resto} s`;
}

// ---------------------------------------------------------------------------
// O que fica guardado
// ---------------------------------------------------------------------------

type Registro = {
  versao: 1;
  tamanho: 4 | 6;
  sal: string;
  resumo: string;
  falhas: number;
  /** Milissegundos desde 1970 até quando a trava vale; `null` livre. */
  travadoAte: number | null;
};

const chaveDoDono = (uid: string) => `senha_do_dono_${uid.replace(/[^A-Za-z0-9._-]/g, '_')}`;

async function resumir(dep: Dependencias, sal: string, senha: string): Promise<string> {
  let atual = await dep.sha256(`${sal}:${senha}`);
  for (let i = 1; i < RODADAS; i += 1) atual = await dep.sha256(`${atual}:${sal}`);
  return atual;
}

async function lerRegistro(dep: Dependencias, uid: string): Promise<Registro | null> {
  const bruto = await dep.ler(chaveDoDono(uid));
  if (bruto === null) return null;
  try {
    const r = JSON.parse(bruto) as Partial<Registro>;
    const tamanhoOk = r.tamanho === 4 || r.tamanho === 6;
    if (r.versao !== 1 || !tamanhoOk || typeof r.sal !== 'string' || typeof r.resumo !== 'string') {
      return null;
    }
    return {
      versao: 1,
      tamanho: r.tamanho as 4 | 6,
      sal: r.sal,
      resumo: r.resumo,
      falhas: typeof r.falhas === 'number' && r.falhas > 0 ? Math.floor(r.falhas) : 0,
      travadoAte: typeof r.travadoAte === 'number' ? r.travadoAte : null,
    };
  } catch {
    // Registro corrompido: tratado como "sem senha". O dono cadastra outra; nunca
    // fica trancado fora por um arquivo ruim.
    return null;
  }
}

const gravarRegistro = (dep: Dependencias, uid: string, r: Registro) =>
  dep.gravar(chaveDoDono(uid), JSON.stringify(r));

// ---------------------------------------------------------------------------
// Operações
// ---------------------------------------------------------------------------

/** O tamanho da senha cadastrada (para a tela saber quantos pontos mostrar), ou `null`. */
export async function tamanhoCadastrado(
  uid: string,
  dep: Dependencias = dependenciasDoAparelho,
): Promise<4 | 6 | null> {
  return (await lerRegistro(dep, uid))?.tamanho ?? null;
}

export type ResultadoDoCadastro = { ok: true } | { ok: false; motivo: string };

export async function cadastrar(
  uid: string,
  senha: string,
  dep: Dependencias = dependenciasDoAparelho,
): Promise<ResultadoDoCadastro> {
  const recusa = recusaDoFormato(senha);
  if (recusa !== null) return { ok: false, motivo: recusa };
  const sal = await dep.sal();
  await gravarRegistro(dep, uid, {
    versao: 1,
    tamanho: senha.length as 4 | 6,
    sal,
    resumo: await resumir(dep, sal, senha),
    falhas: 0,
    travadoAte: null,
  });
  return { ok: true };
}

export type ResultadoDaConferencia =
  | { ok: true }
  | { ok: false; motivo: 'SEM_SENHA' }
  | { ok: false; motivo: 'ERRADA'; restantes: number }
  | { ok: false; motivo: 'TRAVADA'; segundos: number };

export async function conferir(
  uid: string,
  senha: string,
  dep: Dependencias = dependenciasDoAparelho,
): Promise<ResultadoDaConferencia> {
  const r = await lerRegistro(dep, uid);
  if (r === null) return { ok: false, motivo: 'SEM_SENHA' };

  const agora = dep.agora();
  if (r.travadoAte !== null && agora < r.travadoAte) {
    // Travada: nem confere. Quem testa senhas durante a trava não ganha nem a resposta.
    return { ok: false, motivo: 'TRAVADA', segundos: Math.ceil((r.travadoAte - agora) / 1000) };
  }

  if ((await resumir(dep, r.sal, senha)) === r.resumo) {
    await gravarRegistro(dep, uid, { ...r, falhas: 0, travadoAte: null });
    return { ok: true };
  }

  const falhas = r.falhas + 1;
  const trava = segundosDeTrava(falhas);
  await gravarRegistro(dep, uid, {
    ...r,
    falhas,
    travadoAte: trava > 0 ? agora + trava * 1000 : null,
  });
  if (trava > 0) return { ok: false, motivo: 'TRAVADA', segundos: trava };
  return { ok: false, motivo: 'ERRADA', restantes: TENTATIVAS_ANTES_DA_TRAVA - falhas };
}

/** Apaga a senha (sair da conta). A próxima entrada cadastra uma nova. */
export async function esquecer(
  uid: string,
  dep: Dependencias = dependenciasDoAparelho,
): Promise<void> {
  await dep.apagar(chaveDoDono(uid));
}
