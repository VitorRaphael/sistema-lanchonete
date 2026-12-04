/**
 * A configuração do Firebase que o app do dono precisa, e a recusa honesta
 * quando ela não está lá.
 *
 * **Por que isto é um módulo e não seis constantes dentro do `firebase.ts`.**
 * Os valores vêm do `app.json` (`expo.extra.firebase`), que é texto que um
 * humano preenche depois de criar o app Web no console; a `apiKey` entra pelo
 * `app.config.js`, lida do `mobile/.env` (fora do git) — ver
 * `docs/nuvem/configurar-firebase.md`. Preenchido pela metade é o caso que
 * acontece de verdade, e o SDK do Firebase reage a campo faltando com erro de
 * rede no meio do login, dentro de um `try` qualquer, horas depois. Aqui a
 * ausência é conferida uma vez, com nome de campo, e vira uma tela que diz o
 * que falta.
 *
 * **Estes valores não são segredo.** A configuração Web do Firebase viaja
 * dentro de qualquer app que o use e o Google documenta isso: o que protege os
 * dados são as regras do Firestore (etapa 4 do documento acima) e o Auth, não
 * o sigilo da `apiKey`. Mesmo assim ela fica fora do repositório público (no
 * `mobile/.env`), e a chave da service account do PDV, que dá escrita, nunca
 * entra aqui.
 */

import Constants from 'expo-constants';

/** Os campos que o `initializeApp` precisa para Auth + Firestore.
 *
 * `databaseURL`, `storageBucket`, `messagingSenderId` e `measurementId` ficam
 * de fora: são de Realtime Database, Storage, Cloud Messaging e Analytics —
 * quatro produtos que este app não usa. Pedir campo que ninguém lê só cria
 * oportunidade de preencher errado.
 */
export type ConfiguracaoDoFirebase = {
  apiKey: string;
  authDomain: string;
  projectId: string;
  appId: string;
};

const CAMPOS: (keyof ConfiguracaoDoFirebase)[] = [
  'apiKey',
  'authDomain',
  'projectId',
  'appId',
];

export type LeituraDaConfiguracao =
  | { ok: true; configuracao: ConfiguracaoDoFirebase }
  | { ok: false; faltando: string[] };

/**
 * Lê e confere. `bruto` é injetável para o teste não depender do `app.json`.
 *
 * Campo em branco conta como ausente de propósito: `apiKey: ""` no `app.json`
 * é exatamente o estado "ainda não preenchi", e deixá-lo passar faria o SDK
 * subir para falhar depois.
 */
export function lerConfiguracao(bruto: unknown): LeituraDaConfiguracao {
  const tabela = (bruto ?? {}) as Record<string, unknown>;
  const faltando = CAMPOS.filter((campo) => {
    const valor = tabela[campo];
    return typeof valor !== 'string' || valor.trim() === '';
  });

  if (faltando.length > 0) return { ok: false, faltando };

  return {
    ok: true,
    configuracao: {
      apiKey: String(tabela.apiKey).trim(),
      authDomain: String(tabela.authDomain).trim(),
      projectId: String(tabela.projectId).trim(),
      appId: String(tabela.appId).trim(),
    },
  };
}

/** O que está no `app.json` deste build. */
export function configuracaoDoApp(): LeituraDaConfiguracao {
  return lerConfiguracao(Constants.expoConfig?.extra?.firebase);
}
