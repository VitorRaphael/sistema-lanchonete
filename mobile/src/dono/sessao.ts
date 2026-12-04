/**
 * A sessão do dono: entrar, sair, e saber quem está dentro.
 *
 * **Não existe cadastro neste app, de propósito.** A conta do dono é criada no
 * console do Firebase (`docs/nuvem/configurar-firebase.md`), e é isso que
 * impede que qualquer pessoa que instale o aplicativo crie uma conta e peça
 * para ler o faturamento. Também não há "esqueci minha senha" ligado a uma
 * tela: o `sendPasswordResetEmail` existe no SDK e pode entrar depois, mas sem
 * e-mail configurado no projeto ele falha calado, e um botão que não funciona é
 * pior que nenhum.
 *
 * **As mensagens de erro são traduzidas aqui, e a tradução é pura.** O SDK fala
 * inglês e em código (`auth/invalid-credential`), e o que o dono lê precisa ser
 * uma frase. A função que traduz não toca no Firebase — é ela que a suíte
 * cobre, sem subir SDK nenhum.
 */

import {
  Auth,
  User,
  signInWithEmailAndPassword,
  signOut,
  onAuthStateChanged,
} from 'firebase/auth';

export type DonoLogado = {
  uid: string;
  email: string;
};

export function donoDoUsuario(usuario: User): DonoLogado {
  // `email` é anulável no tipo do SDK (conta de telefone ou anônima não tem),
  // e aqui ele existe por construção — a única porta é e-mail e senha. A
  // string vazia é o fecho honesto para um caso que não acontece.
  return { uid: usuario.uid, email: usuario.email ?? '' };
}

/**
 * O que o dono lê quando o login não passa.
 *
 * `invalid-credential` cobre e-mail inexistente E senha errada: desde 2024 o
 * Firebase unifica os dois de propósito (dizer "este e-mail não existe"
 * entrega a lista de quem tem conta). A frase daqui respeita isso e não tenta
 * adivinhar qual dos dois foi.
 */
export function mensagemDoErroDeLogin(erro: unknown): string {
  const codigo =
    typeof erro === 'object' && erro !== null && 'code' in erro
      ? String((erro as { code: unknown }).code)
      : '';

  switch (codigo) {
    case 'auth/invalid-credential':
    case 'auth/invalid-login-credentials':
    case 'auth/wrong-password':
    case 'auth/user-not-found':
      return 'E-mail ou senha não conferem.';
    case 'auth/invalid-email':
      return 'Este e-mail não é válido.';
    case 'auth/user-disabled':
      return 'Esta conta está desativada no Firebase.';
    case 'auth/too-many-requests':
      // O Firebase bloqueia o aparelho depois de várias tentativas. Dizer
      // "tente de novo" sem dizer que há espera faria o dono tentar em laço.
      return 'Muitas tentativas. Espere alguns minutos antes de tentar de novo.';
    case 'auth/network-request-failed':
      return 'Sem internet. O app do dono precisa de conexão — o caixa da loja não.';
    case 'auth/operation-not-allowed':
      return 'O login por e-mail e senha não está ligado no projeto do Firebase.';
    default:
      return 'Não foi possível entrar. Tente de novo em instantes.';
  }
}

export type ResultadoDoLogin =
  | { ok: true; dono: DonoLogado }
  | { ok: false; mensagem: string };

export async function entrar(
  auth: Auth,
  email: string,
  senha: string,
): Promise<ResultadoDoLogin> {
  try {
    // O e-mail vai sem espaço nas pontas e em minúsculas: teclado de celular
    // põe espaço depois do que ele acha que é palavra, e o Firebase trata o
    // e-mail como sensível a espaço. A senha NÃO é tocada — espaço em senha é
    // senha.
    const credencial = await signInWithEmailAndPassword(
      auth,
      email.trim().toLowerCase(),
      senha,
    );
    return { ok: true, dono: donoDoUsuario(credencial.user) };
  } catch (erro) {
    return { ok: false, mensagem: mensagemDoErroDeLogin(erro) };
  }
}

export async function sair(auth: Auth): Promise<void> {
  await signOut(auth);
}

/**
 * Avisa quem está dentro, agora e a cada mudança. Devolve a função que desliga.
 *
 * É este observador, e não o resultado do `entrar`, que manda na tela: o SDK
 * restaura a sessão guardada do AsyncStorage de forma assíncrona, depois de o
 * app já estar na tela. Decidir pelo `auth.currentUser` na abertura mostraria o
 * login para quem já estava logado, por um instante ou de vez.
 */
export function observarSessao(
  auth: Auth,
  aoMudar: (dono: DonoLogado | null) => void,
): () => void {
  return onAuthStateChanged(auth, (usuario) =>
    aoMudar(usuario ? donoDoUsuario(usuario) : null),
  );
}
