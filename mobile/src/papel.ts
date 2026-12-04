/**
 * Qual papel este aparelho escolheu na última vez — atendente ou dono.
 *
 * **Por que isto fica guardado.** A porta de entrada da Fase 4 é uma pergunta
 * que só faz sentido uma vez por aparelho: o celular do garçom é o celular do
 * garçom, e o do dono é o do dono. Sem a lembrança, a abertura do app passaria
 * a ter um toque a mais para sempre — e para o garçom, que abre o app dezenas
 * de vezes num turno, isso é uma piora em relação à Fase 2, onde já pareado
 * caía direto no salão.
 *
 * **Por que no `expo-secure-store` e não num arquivo comum.** Não é segredo,
 * mas é a mesma gaveta onde o pareamento já mora — uma gaveta a mais (e uma
 * dependência a mais) para guardar sete letras não se paga.
 *
 * Quem escolheu "dono" e sai da conta volta a ser perguntado: `esquecerPapel`
 * é chamado no logout, senão o aparelho abriria num login que ninguém pediu.
 */

import * as SecureStore from './cofre';

const CHAVE = 'papel_do_aparelho';

export type Papel = 'atendente' | 'dono' | 'totem';

export async function guardarPapel(papel: Papel): Promise<void> {
  await SecureStore.setItemAsync(CHAVE, papel);
}

/** O papel guardado, ou `null` se este aparelho nunca escolheu. */
export async function papelGuardado(): Promise<Papel | null> {
  const bruto = await SecureStore.getItemAsync(CHAVE);
  // Valor desconhecido vira `null` em vez de confiar no que está na gaveta: um
  // app antigo lendo uma palavra nova não pode cair numa tela que ele não tem.
  return bruto === 'atendente' || bruto === 'dono' || bruto === 'totem' ? bruto : null;
}

export async function esquecerPapel(): Promise<void> {
  await SecureStore.deleteItemAsync(CHAVE);
}
