/**
 * A gaveta do aparelho: `expo-secure-store` no celular, `localStorage` no
 * navegador. O SecureStore não existe na web (quebrava a abertura com
 * "getValueWithKeyAsync is not a function"), e a web só serve para olhar o app
 * no notebook — lá o valor fica em texto no navegador, sem a proteção do Keystore.
 */

import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';

const web = Platform.OS === 'web';

export async function setItemAsync(chave: string, valor: string): Promise<void> {
  if (web) return void globalThis.localStorage.setItem(chave, valor);
  await SecureStore.setItemAsync(chave, valor);
}

export async function getItemAsync(chave: string): Promise<string | null> {
  if (web) return globalThis.localStorage.getItem(chave);
  return SecureStore.getItemAsync(chave);
}

export async function deleteItemAsync(chave: string): Promise<void> {
  if (web) return void globalThis.localStorage.removeItem(chave);
  await SecureStore.deleteItemAsync(chave);
}
