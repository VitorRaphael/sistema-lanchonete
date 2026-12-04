/**
 * A configuração do Firebase do app do dono — V2 Fase 4.
 *
 * O caso que este arquivo existe para prender é o do `app.json` preenchido
 * pela metade: sem a conferência, o SDK sobe e o sintoma aparece como erro de
 * rede no meio do login, em outro arquivo, horas depois.
 */

import { lerConfiguracao } from '../dono/configuracao';

const COMPLETA = {
  apiKey: 'AIzaSyFALSO',
  authDomain: 'projeto-turing.firebaseapp.com',
  projectId: 'projeto-turing',
  appId: '1:123456789:android:abc',
};

describe('lerConfiguracao', () => {
  it('aceita a configuração completa e apara espaços', () => {
    const leitura = lerConfiguracao({ ...COMPLETA, projectId: '  projeto-turing  ' });
    expect(leitura).toEqual({ ok: true, configuracao: COMPLETA });
  });

  it('diz exatamente qual campo falta', () => {
    const leitura = lerConfiguracao({ ...COMPLETA, appId: undefined });
    expect(leitura).toEqual({ ok: false, faltando: ['appId'] });
  });

  it('trata campo em branco como ausente', () => {
    // `""` é o estado do `app.json` versionado: o lugar existe e ninguém
    // preencheu. Deixar passar faria o SDK subir para falhar depois.
    expect(lerConfiguracao({ ...COMPLETA, apiKey: '', authDomain: '   ' })).toEqual({
      ok: false,
      faltando: ['apiKey', 'authDomain'],
    });
  });

  it('recusa a ausência inteira sem explodir', () => {
    // `Constants.expoConfig?.extra?.firebase` é `undefined` num build que nunca
    // teve a seção. Isto não pode ser uma exceção na abertura da tela.
    expect(lerConfiguracao(undefined)).toEqual({
      ok: false,
      faltando: ['apiKey', 'authDomain', 'projectId', 'appId'],
    });
  });

  it('não aceita número no lugar de texto', () => {
    expect(lerConfiguracao({ ...COMPLETA, appId: 12345 })).toEqual({
      ok: false,
      faltando: ['appId'],
    });
  });
});
