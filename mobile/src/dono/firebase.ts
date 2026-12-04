/**
 * A ligação com o Firebase — um lugar só, e preguiçosa.
 *
 * **Preguiçosa porque o garçom não paga por ela.** Este app é um só, com dois
 * papéis (ver o cabeçalho do `App.tsx`): quem abre para lançar pedido na mesa
 * nunca toca no Firebase. Se o `initializeApp` fosse no topo de um módulo
 * importado pelo `App.tsx`, o SDK subiria em toda abertura, no celular do
 * garçom, para nada. `ligar()` só é chamado quando se escolhe "Dono".
 *
 * **Uma instância, sempre.** `initializeApp` chamado duas vezes com o mesmo
 * nome lança `app/duplicate-app`, e `initializeAuth` lança
 * `auth/already-initialized` — e os dois acontecem de verdade com o
 * recarregamento rápido do Expo, que reexecuta módulo sem reiniciar o
 * processo. As três referências ficam guardadas aqui.
 *
 * **Por que `initializeAuth` com `getReactNativePersistence` e não
 * `getAuth`.** O `getAuth` no React Native sobe sem persistência nenhuma: o
 * dono digitaria e-mail e senha a cada abertura do app. Com o AsyncStorage a
 * sessão sobrevive a fechar o app — que é como todo aplicativo se comporta, e
 * é o que o dono vai esperar. Conferido na versão instalada (firebase 12.19,
 * `@firebase/auth/dist/index.rn.d.ts`), porque este nome mudou entre versões
 * do SDK e a documentação antiga ainda circula.
 */

import AsyncStorage from '@react-native-async-storage/async-storage';
import { FirebaseApp, initializeApp } from 'firebase/app';
// @ts-expect-error — `getReactNativePersistence` existe na entrada React
// Native do pacote (`index.rn.d.ts`), mas os tipos públicos que o TypeScript
// resolve aqui são os do navegador, que não a declaram. O Metro escolhe a
// entrada certa em tempo de empacotamento; é só o tipo que não acompanha.
import { Auth, getReactNativePersistence, initializeAuth } from 'firebase/auth';
import { Firestore, getFirestore } from 'firebase/firestore';

import { ConfiguracaoDoFirebase } from './configuracao';

export type Ligacao = {
  app: FirebaseApp;
  auth: Auth;
  banco: Firestore;
};

let ligacao: Ligacao | null = null;

/** Sobe o SDK na primeira chamada; nas seguintes devolve o mesmo. */
export function ligar(configuracao: ConfiguracaoDoFirebase): Ligacao {
  if (ligacao !== null) return ligacao;

  const app = initializeApp(configuracao);
  const auth = initializeAuth(app, {
    persistence: getReactNativePersistence(AsyncStorage),
  });
  ligacao = { app, auth, banco: getFirestore(app) };
  return ligacao;
}
