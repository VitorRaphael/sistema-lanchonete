/**
 * A leitura do QR e do endereço digitado — V2 Fase 2.
 *
 * É o pedaço do app onde um erro não dá sintoma explicável: o garçom aponta a
 * câmera, nada acontece, e não há nada na tela dizendo por quê. Por isso o
 * formato do QR do PDV está trancado aqui, caractere a caractere, junto com o
 * teste de `tests/ui/test_pareamento_na_tela.py` do outro lado — os dois lêem
 * a mesma linha de `docs/mobile/contrato-da-api.md`.
 */

import { apontaParaForaDaRede, lerEnderecoDigitado, lerQr } from '../pareamento';

// Exatamente o que `ui/widgets/pareamento_card.py::url_de_pareamento` monta.
const QR_DO_PDV = 'sistemalanchonete://parear?v=1&papel=totem&url=http://192.168.0.12:8000&token=abc123';

describe('lerQr', () => {
  it('lê o endereço e o token do QR do totem publicado pelo caixa', () => {
    expect(lerQr(QR_DO_PDV)).toEqual({
      url: 'http://192.168.0.12:8000',
      token: 'abc123',
      papel: 'totem',
    });
  });

  it('recusa o QR sem papel (o do garçom do Sistema PDV): a lanchonete só pareia totem', () => {
    expect(lerQr('sistemalanchonete://parear?v=1&url=http://192.168.0.12:8000&token=abc123')).toBeNull();
    expect(lerQr('sistemalanchonete://parear?v=1&papel=atendente&url=http://192.168.0.12:8000&token=a')).toBeNull();
  });

  it('recusa o QR com o esquema do Sistema PDV', () => {
    expect(lerQr('gestorcomercial://parear?v=1&papel=totem&url=http://192.168.0.12:8000&token=a')).toBeNull();
  });

  it('lê QR do totem com papel=totem', () => {
    expect(
      lerQr('sistemalanchonete://parear?v=1&papel=totem&url=http://192.168.0.12:8000&token=tok999'),
    ).toEqual({
      url: 'http://192.168.0.12:8000',
      token: 'tok999',
      papel: 'totem',
    });
  });

  it('recusa QR com papel desconhecido devolvendo null', () => {
    expect(
      lerQr('sistemalanchonete://parear?v=1&papel=cozinha&url=http://192.168.0.12:8000&token=tok'),
    ).toBeNull();
  });

  it('aceita o token urlsafe de verdade, com hífen e sublinhado', () => {
    // `secrets.token_urlsafe(32)` produz exatamente este alfabeto, e um deles
    // partido ao meio por um parse ingênuo daria 401 sem explicação.
    const token = 'xYz-123_abcDEF456ghi-JKL789mno_pqrSTU012vwx';
    expect(lerQr(`sistemalanchonete://parear?v=1&papel=totem&url=http://10.0.0.5:8003&token=${token}`)?.token)
      .toBe(token);
  });

  it('recusa QR de outra coisa', () => {
    // O garçom vai apontar a câmera para nota fiscal, cardápio de concorrente
    // e adesivo de Pix. Nenhum deles pode virar um pareamento.
    expect(lerQr('https://nubank.com.br/pagar/abc')).toBeNull();
    expect(lerQr('00020126360014BR.GOV.BCB.PIX')).toBeNull();
  });

  it('recusa QR do sistema sem token', () => {
    expect(lerQr('sistemalanchonete://parear?v=1&papel=totem&url=http://192.168.0.12:8000')).toBeNull();
  });

  it('recusa QR do sistema sem endereço', () => {
    expect(lerQr('sistemalanchonete://parear?v=1&token=abc123')).toBeNull();
  });

  it('tira a barra do fim, que daria 404 na rota', () => {
    // As rotas são montadas com `${url}/api/v1/...`; a barra dupla não é a
    // mesma coisa para o servidor.
    expect(lerQr('sistemalanchonete://parear?v=1&papel=totem&url=http://192.168.0.12:8000/&token=t')?.url)
      .toBe('http://192.168.0.12:8000');
  });
});

describe('lerEnderecoDigitado', () => {
  it('completa o esquema e a porta do contrato', () => {
    // O que o garçom vai digitar olhando a tela do PDV.
    expect(lerEnderecoDigitado('192.168.0.12')).toBe('http://192.168.0.12:8000');
  });

  it('respeita a porta digitada, que pode não ser a 8000', () => {
    // O servidor pula para a próxima livre até a 8010 quando a 8000 está
    // ocupada — cravar 8000 aqui deixaria esse PDV inalcançável.
    expect(lerEnderecoDigitado('192.168.0.12:8003')).toBe('http://192.168.0.12:8003');
  });

  it('aceita o endereço completo, copiado da tela', () => {
    expect(lerEnderecoDigitado('http://192.168.0.12:8000')).toBe('http://192.168.0.12:8000');
  });

  it('não inventa endereço a partir de espaço em branco', () => {
    expect(lerEnderecoDigitado('   ')).toBeNull();
    expect(lerEnderecoDigitado('')).toBeNull();
  });

  it('tira espaço das pontas, que o teclado do celular adiciona sozinho', () => {
    expect(lerEnderecoDigitado(' 192.168.0.12:8000 ')).toBe('http://192.168.0.12:8000');
  });
});

/**
 * Ajuste de segurança da gerência (B2.1): um QR falso colado na mesa e lido
 * pela câmera do garçom apontaria o app para outro servidor, e a senha de
 * cancelamento digitada no app iria para lá. O caixa só existe na Wi-Fi do
 * food truck: `http://` com IPv4 privado (10/8, 172.16/12, 192.168/16), o
 * mesmo critério de `servidor.ip_da_maquina()` no PDV.
 */
describe('só aceita caixa na rede da lanchonete', () => {
  const qr = (url: string) => `sistemalanchonete://parear?v=1&papel=totem&url=${url}&token=t`;

  it.each([
    'http://10.0.0.1:8000',
    'http://10.255.255.255',
    'http://172.16.0.1:8000',
    'http://172.31.255.255:8010',
    'http://192.168.0.12:8000',
    'http://192.168.0.12',
  ])('lerQr aceita %s', (url) => {
    expect(lerQr(qr(url))?.url).toBe(url);
  });

  it.each([
    'http://172.15.255.255:8000',
    'http://172.32.0.1:8000',
    'http://8.8.8.8:8000',
    'http://200.150.10.1',
    'http://127.0.0.1:8000',
    'http://localhost:8000',
    'https://192.168.0.12:8000',
    'http://caixa.local:8000',
    'http://192.168.0.12.golpe.com:8000',
    'http://golpe.com@192.168.0.12:8000',
    'http://192.168.0.300:8000',
    'http://192.168.0.12:8000/outra-coisa',
    'http://192.168.0.12:99999',
  ])('lerQr recusa %s', (url) => {
    expect(lerQr(qr(url))).toBeNull();
  });

  it('apontaParaForaDaRede diz quando o QR é do sistema mas o endereço não é da loja', () => {
    expect(apontaParaForaDaRede(qr('http://8.8.8.8:8000'))).toBe(true);
    expect(apontaParaForaDaRede(qr('http://localhost:8000'))).toBe(true);
    expect(apontaParaForaDaRede(qr('http://192.168.0.12:8000'))).toBe(false);
    // QR que nem é do sistema continua sendo "não é o do caixa", não "fora da rede".
    expect(apontaParaForaDaRede('00020126360014BR.GOV.BCB.PIX')).toBe(false);
    expect(apontaParaForaDaRede('sistemalanchonete://parear?v=1&token=abc123')).toBe(false);
  });

  it.each([
    ['172.16.0.1', 'http://172.16.0.1:8000'],
    ['172.31.255.255:8005', 'http://172.31.255.255:8005'],
    ['10.0.0.7', 'http://10.0.0.7:8000'],
    ['http://192.168.0.12:8000/', 'http://192.168.0.12:8000'],
  ])('lerEnderecoDigitado aceita %s', (digitado, esperado) => {
    expect(lerEnderecoDigitado(digitado)).toBe(esperado);
  });

  it.each([
    '172.15.0.1',
    '172.32.0.1:8000',
    '8.8.8.8:8000',
    'localhost',
    'localhost:8000',
    '127.0.0.1',
    'https://192.168.0.12:8000',
    'caixa.local',
    'golpe.com:8000',
  ])('lerEnderecoDigitado recusa %s', (digitado) => {
    expect(lerEnderecoDigitado(digitado)).toBeNull();
  });
});
