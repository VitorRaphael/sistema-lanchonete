/**
 * O contrato com o SDK do Firebase — V2 Fase 4.
 *
 * Este arquivo existe por causa de uma armadilha real: **o nome da persistência
 * do Auth no React Native mudou entre versões do SDK**, e a documentação antiga
 * continua circulando. Se ele mudar de novo numa atualização, o sintoma seria
 * `getReactNativePersistence is not a function` na abertura da tela do dono, no
 * celular, e em lugar nenhum antes — o `tsc` não pega, porque os tipos públicos
 * que o TypeScript resolve aqui são os do navegador (é o que o
 * `@ts-expect-error` do `src/dono/firebase.ts` registra).
 *
 * A conferência é na entrada **React Native** do pacote, que é a que o Metro
 * escolhe ao empacotar (campo `react-native` do `package.json` do
 * `@firebase/auth`) — e não na do navegador, que é a que o Node escolheria
 * sozinho e onde esta função não existe.
 *
 * **Por que conferir o texto do pacote e não importá-lo.** O Jest deste projeto
 * não transforma `node_modules` (é o padrão do `jest-expo`), e o SDK usa
 * sintaxe que o Jest não parseia sem isso. Trocar a configuração do Jest do app
 * inteiro — e passar a transformar o Firebase a cada rodada — custaria mais do
 * que esta conferência vale. O que o texto prova é exatamente o que falha na
 * prática: o nome existir ou não existir entre os exports daquela entrada. Que
 * ele é mesmo uma função foi conferido à parte, no Node, e está registrado no
 * `docs/V2.md`; a prova de que o Metro resolve esta entrada é o `expo export`
 * do mesmo dia.
 */

import fs from 'fs';
import path from 'path';

/** Os nomes que `src/dono/firebase.ts` e `src/dono/sessao.ts` importam. */
const PRECISAMOS = [
  'getReactNativePersistence',
  'initializeAuth',
  'signInWithEmailAndPassword',
  'onAuthStateChanged',
  'signOut',
];

it('a entrada React Native do @firebase/auth exporta o que o app importa', () => {
  // O pacote é lido do disco, e não por `require()`: o `exports` do
  // `@firebase/auth` não publica o próprio `package.json`, e importar o módulo
  // é justamente o que o Jest deste projeto não faz (ver o cabeçalho).
  const pasta = path.join(__dirname, '..', '..', 'node_modules', '@firebase', 'auth');
  const manifesto = JSON.parse(
    fs.readFileSync(path.join(pasta, 'package.json'), 'utf8'),
  ) as { 'react-native'?: string };
  const entrada = manifesto['react-native'];

  // Sem este campo o Metro cairia na entrada do navegador e a persistência
  // sumiria sem aviso. Ele é parte do contrato, não um detalhe.
  expect(typeof entrada).toBe('string');

  const codigo = fs.readFileSync(path.join(pasta, entrada as string), 'utf8');

  for (const nome of PRECISAMOS) {
    expect(codigo).toContain(`exports.${nome} =`);
  }
});
