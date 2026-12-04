/**
 * A leitura do espelho — o lado do dono do que a Fase 3 subiu.
 *
 * O espelho grava em `restaurantes/{id}/vendas`, `/turnos` e `/movimentos`
 * ([[docs/nuvem/README]]). Este módulo faz duas coisas, e de propósito só
 * estas duas enquanto o escopo do app do dono não estiver desenhado:
 *
 * 1. **Descobrir QUAL restaurante este dono lê**, por `donos/{uid}`.
 * 2. **Provar a ligação**, contando o que existe em cada coleção e trazendo a
 *    última venda.
 *
 * **Por que o restaurante vem de um documento e não do `app.json`.** O
 * `restaurante_id` da máquina de desenvolvimento é `dev` e o da máquina do pai
 * é `foodtruck` (decisão de 2026-09-26, [[docs/V2]]). Cravá-lo no app faria
 * dois builds do mesmo aplicativo, e o dia em que houver uma segunda loja
 * faria três. Mais importante: as regras do Firestore precisam de um lugar no
 * banco para responder "este uid pode ler este restaurante?", e esse lugar é
 * exatamente `donos/{uid}` — o app e as regras leem o mesmo documento, então
 * não há como a tela achar que pode ler o que o banco vai recusar.
 *
 * **O dinheiro continua chegando como texto e sendo exibido como veio.** Vale
 * aqui a mesma regra do app do atendente (`mobile/README.md`): o espelho grava
 * `"146.00"` como `string` justamente para o centavo não virar
 * `0.30000000000000004` no caminho. Nada neste módulo converte valor para
 * número.
 */

import {
  Firestore,
  collection,
  doc,
  getCountFromServer,
  getDoc,
  getDocs,
  limit,
  orderBy,
  query,
} from 'firebase/firestore';

/** O que `donos/{uid}` carrega. Um campo, e é o que as regras também leem. */
export function lerRestauranteId(dados: unknown): string | null {
  const tabela = (dados ?? {}) as Record<string, unknown>;
  const id = tabela.restaurante_id;
  if (typeof id !== 'string' || id.trim() === '') return null;
  return id.trim();
}

export type VinculoDoDono =
  | { ok: true; restauranteId: string }
  | { ok: false; mensagem: string };

/**
 * Qual restaurante este dono lê.
 *
 * Documento ausente é o caso que acontece: a conta foi criada no console e o
 * `donos/{uid}` esqueceu. A frase diz o que fazer, e inclui o uid — que é o
 * dado que a pessoa vai precisar copiar para o console.
 */
export async function vinculoDoDono(
  banco: Firestore,
  uid: string,
): Promise<VinculoDoDono> {
  try {
    const instantaneo = await getDoc(doc(banco, 'donos', uid));
    const id = instantaneo.exists() ? lerRestauranteId(instantaneo.data()) : null;
    if (id === null) {
      return {
        ok: false,
        mensagem:
          `Esta conta entrou, mas não está ligada a nenhuma loja. ` +
          `Crie o documento donos/${uid} com o campo restaurante_id.`,
      };
    }
    return { ok: true, restauranteId: id };
  } catch (erro) {
    return { ok: false, mensagem: mensagemDoErroDaNuvem(erro) };
  }
}

export type UltimaVenda = {
  id: string;
  fechadaEm: string | null;
  valorTotal: string | null;
  mesa: number | null;
};

export type ResumoDoEspelho = {
  vendas: number;
  turnos: number;
  movimentos: number;
  ultimaVenda: UltimaVenda | null;
};

/**
 * A prova de que a ligação inteira funciona: Auth, regra e dado.
 *
 * As contagens vêm do `getCountFromServer`, a agregação do Firestore: ela
 * devolve o número sem baixar os documentos, então provar a ligação não custa
 * leitura de 27 documentos (nem de 27 mil, no dia em que forem). A última
 * venda vem inteira porque é ela que mostra que os campos atravessaram —
 * contagem certa com campo ilegível não é ligação boa.
 */
export async function resumoDoEspelho(
  banco: Firestore,
  restauranteId: string,
): Promise<ResumoDoEspelho> {
  const raiz = `restaurantes/${restauranteId}`;
  const [vendas, turnos, movimentos] = await Promise.all([
    getCountFromServer(collection(banco, `${raiz}/vendas`)),
    getCountFromServer(collection(banco, `${raiz}/turnos`)),
    getCountFromServer(collection(banco, `${raiz}/movimentos`)),
  ]);

  // `fechada_em` é ISO-8601 sem fuso, gravado pelo Núcleo como a hora da loja
  // (`nuvem/documentos.py::instante`). Ordenar por ele como string funciona
  // porque ISO-8601 ordena igual em texto e em tempo — é para isso que ele
  // serve. Venda cancelada não tem `fechada_em` e fica fora desta consulta,
  // que é o certo para "a última venda".
  const ultimas = await getDocs(
    query(
      collection(banco, `${raiz}/vendas`),
      orderBy('fechada_em', 'desc'),
      limit(1),
    ),
  );

  const primeira = ultimas.docs[0];
  const dados = (primeira?.data() ?? {}) as Record<string, unknown>;

  return {
    vendas: vendas.data().count,
    turnos: turnos.data().count,
    movimentos: movimentos.data().count,
    ultimaVenda: primeira
      ? {
          id: primeira.id,
          fechadaEm: texto(dados.fechada_em),
          valorTotal: texto(dados.valor_total),
          mesa: typeof dados.mesa === 'number' ? dados.mesa : null,
        }
      : null,
  };
}

function texto(valor: unknown): string | null {
  return typeof valor === 'string' ? valor : null;
}

/** O que o dono lê quando a leitura não passa. */
export function mensagemDoErroDaNuvem(erro: unknown): string {
  const codigo =
    typeof erro === 'object' && erro !== null && 'code' in erro
      ? String((erro as { code: unknown }).code)
      : '';

  switch (codigo) {
    case 'permission-denied':
      // A regra do Firestore recusou. Não é senha errada nem internet: é a
      // etapa 4 do documento do Firebase não ter sido feita, ou o
      // `donos/{uid}` apontar para outro restaurante.
      return 'O Firestore recusou a leitura. Confira as regras de segurança e o vínculo desta conta com a loja.';
    case 'unavailable':
      return 'Sem conexão com o Firestore agora. O caixa da loja segue vendendo — isto aqui é só o espelho.';
    case 'unauthenticated':
      return 'A sessão expirou. Entre de novo.';
    case 'failed-precondition':
      // Acontece com `orderBy` em campo sem índice composto. Dizer "índice"
      // é o que leva a pessoa ao console; "erro inesperado" não leva a nada.
      return 'O Firestore pediu um índice para esta consulta. O link para criá-lo aparece no console do Firebase.';
    default:
      return 'Não foi possível ler os dados da loja agora.';
  }
}
