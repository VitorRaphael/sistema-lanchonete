/**
 * As fotos do cardápio no app do dono. Ninguém as envia pelo celular: o dono já as
 * cadastrou no PDV, e o espelho as publica em `cardapio/fotos-N` ligadas ao NOME do
 * produto (`nuvem/cardapio.py`). Os rankings e as vendas só trazem o nome, então é por
 * ele que o app acha a foto — sem acento, caixa ou espaço sobrando, como o PDV compara.
 */

import { Firestore, doc, getDoc } from 'firebase/firestore';

/** nome normalizado → `data:image/jpeg;base64,…` */
export type FotosDoCardapio = Record<string, string>;

export function chaveDoNome(nome: string): string {
  return nome
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim();
}

/** Lê UMA parte; devolve as fotos dela e quantas partes existem (0 se o documento não presta). */
export function lerParte(dados: unknown): { fotos: FotosDoCardapio; partes: number } {
  const t = (dados ?? {}) as Record<string, unknown>;
  const partes = typeof t.partes === 'number' && t.partes > 0 ? Math.floor(t.partes) : 0;
  const fotos: FotosDoCardapio = {};
  if (!Array.isArray(t.produtos)) return { fotos, partes };
  for (const bruto of t.produtos) {
    const p = (bruto ?? {}) as Record<string, unknown>;
    if (typeof p.nome === 'string' && typeof p.foto === 'string' && p.foto !== '') {
      fotos[chaveDoNome(p.nome)] = `data:image/jpeg;base64,${p.foto}`;
    }
  }
  return { fotos, partes };
}

/** Todas as partes, em sequência. Sem o primeiro documento: `{}` (a tela fica com as iniciais). */
export async function lerFotosDoCardapio(banco: Firestore, restauranteId: string): Promise<FotosDoCardapio> {
  const ler = (n: number) => getDoc(doc(banco, 'restaurantes', restauranteId, 'cardapio', `fotos-${n}`));
  const primeira = await ler(1);
  if (!primeira.exists()) return {};
  const { fotos, partes } = lerParte(primeira.data());
  const resto = await Promise.all(Array.from({ length: Math.max(0, partes - 1) }, (_, i) => ler(i + 2)));
  for (const parte of resto) {
    if (parte.exists()) Object.assign(fotos, lerParte(parte.data()).fotos);
  }
  return fotos;
}
