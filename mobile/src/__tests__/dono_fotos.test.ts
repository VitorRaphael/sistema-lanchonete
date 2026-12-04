import { chaveDoNome, lerParte } from '../dono/fotos';

describe('fotos do cardápio', () => {
  it('acha o produto pelo nome sem depender de acento, caixa ou espaço', () => {
    expect(chaveDoNome('  Pão  de Alho ')).toBe(chaveDoNome('pao de alho'));
    expect(chaveDoNome('X-Bacon')).not.toBe(chaveDoNome('X-Burger'));
  });

  it('lê uma parte: foto por nome, e quantas partes existem', () => {
    const { fotos, partes } = lerParte({
      partes: 3,
      produtos: [
        { nome: 'Coca Cola Lata', foto: 'QUJD' },
        { nome: 'Sem foto', foto: '' },
        { nome: 42, foto: 'x' },
      ],
    });
    expect(partes).toBe(3);
    expect(Object.keys(fotos)).toEqual([chaveDoNome('Coca Cola Lata')]);
    expect(fotos[chaveDoNome('Coca Cola Lata')]).toBe('data:image/jpeg;base64,QUJD');
  });

  it('documento torto não derruba: vira vazio', () => {
    expect(lerParte(null)).toEqual({ fotos: {}, partes: 0 });
    expect(lerParte({ partes: 1, produtos: 'x' })).toEqual({ fotos: {}, partes: 1 });
  });
});
