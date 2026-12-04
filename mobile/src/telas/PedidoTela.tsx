/**
 * Montar e mandar o pedido de uma mesa.
 *
 * **O que esta tela deliberadamente NÃO faz: conta de dinheiro.** Não há
 * "total do carrinho" em lugar nenhum, e não é esquecimento — é a regra 1 do
 * contrato. Somar `preco × quantidade` aqui seria fazer em ponto flutuante,
 * no celular, a conta que o Núcleo faz em `Decimal`; na primeira divergência de
 * centavo, o cliente estaria vendo um número e a cozinha outro. O que a tela
 * mostra é a CONTAGEM de itens, e o total chega pronto na resposta do envio.
 *
 * O cardápio é lido uma vez ao abrir. Ele já vem filtrado pelo Núcleo — só o
 * que é vendável agora —, então não há o que esconder aqui.
 *
 * **Não se sai da mesa com pedido anotado e não enviado** (a regra do PDV,
 * `MesaDetalheView.tentar_sair`). Toda saída — a seta, "Ver conta" e o voltar
 * do Android — passa por `tentarSair`: sem pendência sai na hora; com pendência
 * abre o cartão "Itens pendentes" com as três escolhas do PDV (Enviar e sair,
 * Descartar e sair, Continuar editando). Nunca se perde o pedido em silêncio.
 *
 * O botão de enviar desliga enquanto a promessa não resolve. É a trava
 * combinada no contrato v1, que não tem idempotência por chave: dois toques
 * seriam dois pedidos, e a comanda do cliente sairia duplicada.
 *
 * Todo envio leva `funcionario_id`: quem está atendendo neste celular,
 * escolhido em "Quem está atendendo?" (B2.2). É por ele que o Núcleo grava o
 * garçom da comanda (`definir_atendente`). Se o Núcleo recusa essa pessoa
 * (desativada ou excluída no PDV), o carrinho volta ao App, que pergunta de
 * novo quem atende e reabre a mesa com ele (`carrinhoInicial`): o pedido
 * anotado não se perde.
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ActivityIndicator,
  BackHandler,
  FlatList,
  Image,
  KeyboardAvoidingView,
  Modal,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { cores } from '../cores';
import {
  ATENDENTE_INDISPONIVEL,
  Cardapio,
  MesaDoSalao,
  OBSERVACAO_MAXIMA,
  PedidoAceito,
  ProdutoDoCardapio,
  QUANTIDADE_MAXIMA_POR_ITEM,
} from '../contrato';
import { criarControleDeChave } from '../idempotencia';
import { Conexao, FalhaDoNucleo, cardapio as buscarCardapio, enviarPedido, fotosDoCardapio } from '../nucleo';
import { Cartao, Toque } from '../ui';
import { EntradaDeTexto } from './EntradaDeTexto';
import {
  IconeBusca,
  IconeMais,
  IconeMenos,
  IconeSetaCima,
  IconeVoltar,
  PilulaNova,
  numerosTabulares,
  visual,
} from './visualAtendente';

type Props = {
  conexao: Conexao;
  mesa: MesaDoSalao;
  aoVoltar: () => void;
  aoEnviar: (resultado: PedidoAceito) => void;
  aoFalhar: (falha: FalhaDoNucleo) => void;
  /** Abre a conta da mesa (ver itens, cancelar). Só existe quando a mesa tem conta. */
  aoVerConta: () => void;
  /** Quem está atendendo neste celular (B2.2): vai em todo pedido. `null` no
   * app do dono: o pedido sai como "Caixa". */
  funcionarioId: number | null;
  /** O Núcleo recusou quem atende: o pedido anotado volta ao App, que pergunta de novo. */
  aoAtendenteRecusado: (mensagem: string, carrinho: LinhaDoCarrinho[]) => void;
  /** O pedido que estava anotado quando o Núcleo recusou quem atendia. */
  carrinhoInicial?: LinhaDoCarrinho[];
};

/** Uma linha do carrinho. `observacao` é por linha, como no PDV. */
export type LinhaDoCarrinho = {
  produto: ProdutoDoCardapio;
  quantidade: number;
  observacao: string;
};

export function PedidoTela({
  conexao,
  mesa,
  aoVoltar,
  aoEnviar,
  aoFalhar,
  aoVerConta,
  funcionarioId,
  aoAtendenteRecusado,
  carrinhoInicial,
}: Props) {
  const [menu, setMenu] = useState<Cardapio | null>(null);
  /** id do produto → JPEG em base64. Chega depois do cardápio e, se falhar, ficam as iniciais. */
  const [fotos, setFotos] = useState<Record<string, string>>({});
  const [categoriaAberta, setCategoriaAberta] = useState<number | null>(null);
  const [carrinho, setCarrinho] = useState<LinhaDoCarrinho[]>(carrinhoInicial ?? []);
  const [enviando, setEnviando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [busca, setBusca] = useState('');
  const [carrinhoAberto, setCarrinhoAberto] = useState(false);
  /** Para onde o atendente queria ir quando o cartão "Itens pendentes" abriu. */
  const [saidaPendente, setSaidaPendente] = useState<(() => void) | null>(null);

  /** Ponto único de saída: o `tentar_sair` do PDV. */
  function tentarSair(destino: () => void) {
    if (carrinho.length === 0) {
      destino();
      return;
    }
    setSaidaPendente(() => destino);
  }

  // O voltar do Android é uma saída como as outras. Sem pendência o sistema
  // segue o comportamento de sempre; com pendência, abre o cartão. A ref leva
  // o carrinho atual até o ouvinte sem registrá-lo de novo a cada item.
  const temPendencia = useRef(false);
  const aoVoltarAtual = useRef(aoVoltar);
  useEffect(() => {
    temPendencia.current = carrinho.length > 0;
    aoVoltarAtual.current = aoVoltar;
  }, [carrinho.length, aoVoltar]);
  useEffect(() => {
    const assinatura = BackHandler.addEventListener('hardwareBackPress', () => {
      if (!temPendencia.current) return false;
      setSaidaPendente(() => aoVoltarAtual.current);
      return true;
    });
    return () => assinatura.remove();
  }, []);

  useEffect(() => {
    let vivo = true;
    (async () => {
      try {
        const resposta = await buscarCardapio(conexao);
        if (!vivo) return;
        setMenu(resposta);
        setCategoriaAberta(resposta.categorias[0]?.id ?? null);
        fotosDoCardapio(conexao)
          .then((r) => vivo && setFotos(r.fotos))
          .catch(() => undefined);
      } catch (falha) {
        if (!vivo) return;
        if (falha instanceof FalhaDoNucleo && (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO')) {
          aoFalhar(falha);
          return;
        }
        setErro(falha instanceof FalhaDoNucleo ? falha.message : 'Não foi possível ler o cardápio.');
      }
    })();
    return () => {
      vivo = false;
    };
  }, [conexao, aoFalhar]);

  const visiveis = useMemo(() => {
    if (!menu) return [];
    const termo = busca.trim().toLowerCase();
    if (termo) {
      // Buscando, a categoria deixa de filtrar: quem digita "coca" quer a
      // Coca, esteja ela na aba que estiver.
      return menu.produtos.filter((p) => p.nome.toLowerCase().includes(termo));
    }
    return menu.produtos.filter((p) => p.categoria_id === categoriaAberta);
  }, [menu, categoriaAberta, busca]);

  const itens = carrinho.reduce((soma, linha) => soma + linha.quantidade, 0);

  // Quantas unidades de cada produto já estão no carrinho — contagem, não
  // dinheiro. É o que deixa a lista dizer "este já foi" sem abrir o carrinho.
  const noCarrinho = useMemo(() => {
    const por = new Map<number, number>();
    for (const linha of carrinho) {
      por.set(linha.produto.id, (por.get(linha.produto.id) ?? 0) + linha.quantidade);
    }
    return por;
  }, [carrinho]);

  const chaveDoEnvio = useRef(criarControleDeChave());

  function acrescentar(produto: ProdutoDoCardapio) {
    chaveDoEnvio.current.limpar();
    setCarrinho((atual) => {
      // Agrupa por produto SÓ enquanto a linha não tem observação: "sem cebola"
      // e "com tudo" são dois pedidos diferentes para a cozinha, e juntá-los
      // faria a bobina sair mentindo.
      const existente = atual.findIndex((l) => l.produto.id === produto.id && !l.observacao);
      if (existente >= 0) {
        // O Núcleo recusa mais de 99 numa linha (422): o "+" simplesmente para.
        if (atual[existente].quantidade >= QUANTIDADE_MAXIMA_POR_ITEM) return atual;
        const copia = [...atual];
        copia[existente] = { ...copia[existente], quantidade: copia[existente].quantidade + 1 };
        return copia;
      }
      return [...atual, { produto, quantidade: 1, observacao: '' }];
    });
  }

  function mudarQuantidade(indice: number, delta: number) {
    chaveDoEnvio.current.limpar();
    setCarrinho((atual) => {
      const copia = [...atual];
      const nova = copia[indice].quantidade + delta;
      if (nova <= 0) return copia.filter((_, i) => i !== indice);
      if (nova > QUANTIDADE_MAXIMA_POR_ITEM) return atual;
      copia[indice] = { ...copia[indice], quantidade: nova };
      return copia;
    });
  }

  /** O "−" da lista: tira uma unidade da última linha desse produto. */
  function diminuirProduto(produto: ProdutoDoCardapio) {
    const indice = carrinho.map((l) => l.produto.id).lastIndexOf(produto.id);
    if (indice >= 0) mudarQuantidade(indice, -1);
  }

  function mudarObservacao(indice: number, texto: string) {
    chaveDoEnvio.current.limpar();
    setCarrinho((atual) => {
      const copia = [...atual];
      copia[indice] = { ...copia[indice], observacao: texto };
      return copia;
    });
  }

  async function enviar() {
    if (enviando || carrinho.length === 0) return;
    setEnviando(true);
    setErro(null);
    const chave = chaveDoEnvio.current.obter();
    try {
      const resultado = await enviarPedido(conexao, {
        // Mesa OU comanda, nunca as duas: a mesa que já tem conta aberta entra
        // pela comanda, senão o Núcleo recusa com 409.
        ...(mesa.comanda_id !== null
          ? { comanda_id: mesa.comanda_id }
          : { mesa_id: mesa.id }),
        funcionario_id: funcionarioId,
        chave,
        itens: carrinho.map((linha) => ({
          produto_id: linha.produto.id,
          quantidade: linha.quantidade,
          observacao: linha.observacao.trim() || null,
        })),
      });
      chaveDoEnvio.current.limpar();
      aoEnviar(resultado);
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo && (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO')) {
        aoFalhar(falha);
        return;
      }
      if (falha instanceof FalhaDoNucleo && falha.codigoDoNucleo === ATENDENTE_INDISPONIVEL) {
        // Nada foi gravado (o Núcleo recusa tudo ou nada): o pedido segue anotado.
        aoAtendenteRecusado(falha.message, carrinho);
        return;
      }
      setErro(falha instanceof FalhaDoNucleo ? falha.message : 'O pedido não foi enviado.');
    } finally {
      setEnviando(false);
    }
  }

  if (!menu && !erro) {
    return (
      <View style={[estilos.tela, estilos.centro]}>
        <ActivityIndicator color={cores.acento} size="large" />
      </View>
    );
  }

  const rotuloItens = `${itens} ${itens === 1 ? 'item' : 'itens'}`;

  return (
    <KeyboardAvoidingView
      style={estilos.tela}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <View style={estilos.cabecalho}>
        <Toque
          accessibilityRole="button"
          accessibilityLabel="Voltar ao salão"
          onPress={() => tentarSair(aoVoltar)}
          hitSlop={12}
          style={estilos.voltar}
        >
          <IconeVoltar cor={visual.acento} />
        </Toque>
        <View style={estilos.cabecalhoTexto}>
          <Text accessibilityRole="header" style={estilos.titulo}>
            Mesa {mesa.numero}
          </Text>
          <Text style={estilos.subtitulo}>
            {mesa.comanda_id !== null ? 'Adicionando à conta aberta' : 'Abrindo a conta desta mesa'}
          </Text>
        </View>
        {mesa.comanda_id !== null ? (
          <Toque
            accessibilityRole="button"
            accessibilityLabel="Ver conta e cancelar itens"
            onPress={() => tentarSair(aoVerConta)}
            hitSlop={8}
            style={estilos.verConta}
          >
            <Text style={estilos.verContaTexto}>Ver conta</Text>
          </Toque>
        ) : null}
      </View>

      {/* Teclado próprio de letras (ver `EntradaDeTexto`): a lista de trás já filtra a cada letra. */}
      <EntradaDeTexto
        valor={busca}
        aoMudar={setBusca}
        tipo="letras"
        rotulo="Buscar no cardápio"
        placeholder="Buscar no cardápio"
        maxLength={60}
        icone={<IconeBusca cor={visual.textoFraco} tamanho={18} />}
        style={estilos.busca}
      />

      {!busca.trim() ? (
        <View style={estilos.abasCaixa}>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={estilos.abas}
          >
            {menu?.categorias.map((categoria) => (
              <PilulaNova
                key={categoria.id}
                rotulo={categoria.nome}
                ativa={categoria.id === categoriaAberta}
                aoTocar={() => setCategoriaAberta(categoria.id)}
              />
            ))}
          </ScrollView>
        </View>
      ) : null}

      <FlatList
        style={estilos.lista}
        contentContainerStyle={estilos.listaConteudo}
        data={visiveis}
        keyExtractor={(produto) => String(produto.id)}
        keyboardShouldPersistTaps="handled"
        ListEmptyComponent={
          <Text style={estilos.vazio}>
            {busca.trim() ? 'Nada com esse nome no cardápio.' : 'Esta categoria está vazia.'}
          </Text>
        }
        renderItem={({ item }) => {
          const qtd = noCarrinho.get(item.id) ?? 0;
          return (
            <Toque
              accessibilityRole="button"
              accessibilityLabel={`Adicionar ${item.nome}, R$ ${item.preco}${qtd ? `, ${qtd} no pedido` : ''}`}
              vibrar={false}
              style={[estilos.produto, qtd > 0 && estilos.produtoNoCarrinho]}
              onPress={() => acrescentar(item)}
            >
              <FotoDoProduto base64={fotos[String(item.id)]} />
              <View style={estilos.produtoTexto}>
                <Text style={estilos.produtoNome}>{item.nome}</Text>
                {/* String, como veio. */}
                <Text style={[estilos.produtoPreco, numerosTabulares]}>R$ {item.preco}</Text>
              </View>
              {qtd > 0 ? (
                <View style={estilos.stepperLista}>
                  <Toque
                    accessibilityRole="button"
                    accessibilityLabel={`Diminuir ${item.nome}`}
                    onPress={() => diminuirProduto(item)}
                    hitSlop={8}
                    style={estilos.stepperToque}
                  >
                    <IconeMenos cor={visual.acento} />
                  </Toque>
                  <Text style={[estilos.stepperValor, numerosTabulares]}>{qtd}</Text>
                  <Toque
                    accessibilityRole="button"
                    accessibilityLabel={`Aumentar ${item.nome}`}
                    onPress={() => acrescentar(item)}
                    hitSlop={8}
                    style={estilos.stepperToque}
                  >
                    <IconeMais cor={visual.acento} />
                  </Toque>
                </View>
              ) : (
                <View style={estilos.botaoMais}>
                  <IconeMais cor={visual.acento} />
                </View>
              )}
            </Toque>
          );
        }}
      />

      {erro ? (
        <Cartao tom="perigo" style={estilos.erroCartao}>
          <Text style={estilos.erro}>{erro}</Text>
        </Cartao>
      ) : null}

      <View style={estilos.rodape}>
        {carrinho.length > 0 ? (
          <>
            {carrinhoAberto ? (
              <ScrollView style={estilos.carrinho} keyboardShouldPersistTaps="handled">
                {carrinho.map((linha, indice) => (
                  <View key={`${linha.produto.id}-${indice}`} style={estilos.linhaCarrinho}>
                    <View style={estilos.stepperLista}>
                      <Toque
                        accessibilityRole="button"
                        accessibilityLabel={`Diminuir ${linha.produto.nome}`}
                        onPress={() => mudarQuantidade(indice, -1)}
                        hitSlop={8}
                        style={estilos.stepperToque}
                      >
                        <IconeMenos cor={visual.acento} />
                      </Toque>
                      <Text style={[estilos.stepperValor, numerosTabulares]}>{linha.quantidade}</Text>
                      <Toque
                        accessibilityRole="button"
                        accessibilityLabel={`Aumentar ${linha.produto.nome}`}
                        onPress={() => mudarQuantidade(indice, +1)}
                        hitSlop={8}
                        style={estilos.stepperToque}
                      >
                        <IconeMais cor={visual.acento} />
                      </Toque>
                    </View>
                    <View style={estilos.linhaTexto}>
                      <Text style={estilos.produtoNome}>{linha.produto.nome}</Text>
                      <EntradaDeTexto
                        valor={linha.observacao}
                        aoMudar={(texto) => mudarObservacao(indice, texto)}
                        tipo="letras"
                        rotulo={`Observação de ${linha.produto.nome}`}
                        placeholder="Observação (ex.: sem cebola)"
                        maxLength={OBSERVACAO_MAXIMA}
                        style={estilos.observacao}
                      />
                    </View>
                  </View>
                ))}
              </ScrollView>
            ) : null}
            {/*
              Sem subtotal de propósito: o app nunca soma dinheiro (regra 1 do
              contrato). A barra mostra a contagem; o total chega pronto do Núcleo.
            */}
            <Toque
              accessibilityRole="button"
              accessibilityLabel={carrinhoAberto ? 'Recolher o pedido' : 'Abrir o pedido'}
              accessibilityState={{ expanded: carrinhoAberto }}
              vibrar={false}
              onPress={() => setCarrinhoAberto((aberto) => !aberto)}
              style={estilos.barraDoPedido}
            >
              <View style={carrinhoAberto ? estilos.setaAberta : undefined}>
                <IconeSetaCima cor={visual.textoFraco} />
              </View>
              <Text style={estilos.barraTexto}>Pedido • {rotuloItens}</Text>
            </Toque>
          </>
        ) : null}

        <Toque
          accessibilityRole="button"
          accessibilityLabel={
            itens === 0 ? 'Toque num produto para começar' : `Enviar ${rotuloItens} para a produção`
          }
          accessibilityState={{ disabled: carrinho.length === 0 || enviando, busy: enviando }}
          disabled={carrinho.length === 0 || enviando}
          onPress={() => void enviar()}
          style={[estilos.enviar, carrinho.length === 0 && estilos.enviarDesligado]}
        >
          {enviando ? (
            <ActivityIndicator color={visual.acentoTexto} />
          ) : (
            <Text style={[estilos.enviarTexto, carrinho.length === 0 && estilos.enviarTextoDesligado]}>
              {itens === 0 ? 'Toque num produto para começar' : `Enviar ${rotuloItens} para a produção`}
            </Text>
          )}
        </Toque>
      </View>
      <Modal
        visible={saidaPendente !== null}
        transparent
        animationType="fade"
        onRequestClose={() => setSaidaPendente(null)}
      >
        <View style={estilos.escurecedor}>
          <View style={estilos.cartaoPendente}>
            <Text accessibilityRole="header" style={estilos.pendenteTitulo}>
              Itens pendentes
            </Text>
            <Text style={estilos.pendenteTexto}>
              {`Existem ${rotuloItens} anotados que não foram enviados. O que deseja fazer?`}
            </Text>
            <Toque
              accessibilityRole="button"
              accessibilityLabel="Enviar e sair"
              disabled={enviando}
              onPress={() => {
                // Sai só se o pedido for aceito: `enviar` já leva ao resultado
                // (com o aviso âmbar, se a cozinha não imprimiu). Se falhar, o
                // atendente fica na mesa com o pedido e a mensagem do Núcleo.
                setSaidaPendente(null);
                void enviar();
              }}
              style={estilos.pendenteEnviar}
            >
              <Text style={estilos.enviarTexto}>Enviar e sair</Text>
            </Toque>
            <Toque
              accessibilityRole="button"
              accessibilityLabel="Descartar e sair"
              onPress={() => {
                const destino = saidaPendente;
                setSaidaPendente(null);
                setCarrinho([]);
                destino?.();
              }}
              style={estilos.pendenteDescartar}
            >
              <Text style={estilos.pendenteDescartarTexto}>Descartar e sair</Text>
            </Toque>
            <Toque
              accessibilityRole="button"
              accessibilityLabel="Continuar editando"
              onPress={() => setSaidaPendente(null)}
              style={estilos.pendenteContinuar}
            >
              <Text style={estilos.pendenteContinuarTexto}>Continuar editando</Text>
            </Toque>
          </View>
        </View>
      </Modal>
    </KeyboardAvoidingView>
  );
}

/** A foto que o dono cadastrou no PDV; sem ela, o quadrado cinza liso. */
function FotoDoProduto({ base64 }: { base64?: string }) {
  if (base64) {
    return (
      <Image
        source={{ uri: `data:image/jpeg;base64,${base64}` }}
        accessibilityIgnoresInvertColors
        style={estilos.foto}
      />
    );
  }
  return <View style={estilos.foto} />;
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: visual.fundo },
  centro: { justifyContent: 'center', alignItems: 'center' },

  cabecalho: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    paddingHorizontal: 16,
    paddingTop: 12,
    paddingBottom: 8,
  },
  voltar: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center', marginLeft: -8 },
  cabecalhoTexto: { flex: 1 },
  titulo: { color: visual.texto, fontSize: 20, fontWeight: '700' },
  subtitulo: { color: visual.textoFraco, fontSize: 12 },
  verConta: { paddingHorizontal: 12, height: 36, justifyContent: 'center' },
  verContaTexto: { color: visual.acentoDestaque, fontSize: 14, fontWeight: '700' },

  busca: {
    height: 44,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    marginHorizontal: 16,
    paddingHorizontal: 16,
    borderRadius: visual.raio,
    backgroundColor: visual.superficie,
    borderWidth: 1,
    borderColor: visual.borda,
  },

  // `alignItems: flex-start` no contêiner impede o ScrollView horizontal de
  // esticar as pílulas na vertical (o defeito de "pílulas gigantes" da versão anterior).
  abasCaixa: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    borderBottomWidth: 1,
    borderBottomColor: visual.borda,
    marginTop: 4,
  },
  abas: { paddingHorizontal: 16, gap: 8, paddingVertical: 10, alignItems: 'center' },

  lista: { flex: 1 },
  listaConteudo: { paddingHorizontal: 16, paddingTop: 12, paddingBottom: 16, gap: 10 },
  produto: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 12,
    borderRadius: visual.raio,
    backgroundColor: visual.cartao,
    borderWidth: 1,
    borderColor: visual.borda,
  },
  produtoNoCarrinho: { borderColor: visual.acentoBordaSuave, backgroundColor: visual.cartaoNoPedido },
  foto: {
    width: 56,
    height: 56,
    borderRadius: 12,
    backgroundColor: visual.controle,
    borderWidth: 1,
    borderColor: visual.borda,
    flexShrink: 0,
  },
  produtoTexto: { flex: 1 },
  produtoNome: { color: visual.texto, fontSize: 16, fontWeight: '600', lineHeight: 20 },
  produtoPreco: { color: visual.acentoDestaque, fontSize: 14, fontWeight: '700', marginTop: 4 },
  botaoMais: {
    width: 44,
    height: 44,
    borderRadius: 12,
    backgroundColor: visual.controle,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepperLista: {
    height: 44,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 4,
    borderRadius: 12,
    backgroundColor: visual.controle,
  },
  stepperToque: { width: 36, height: 44, alignItems: 'center', justifyContent: 'center' },
  stepperValor: {
    color: visual.texto,
    fontSize: 14,
    fontWeight: '700',
    minWidth: 16,
    textAlign: 'center',
  },
  vazio: { color: visual.textoFraco, padding: 24, textAlign: 'center' },

  rodape: {
    padding: 12,
    gap: 8,
    backgroundColor: visual.fundo,
    borderTopWidth: 1,
    borderTopColor: visual.borda,
  },
  carrinho: { maxHeight: 240 },
  linhaCarrinho: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingVertical: 6 },
  linhaTexto: { flex: 1, gap: 4 },
  observacao: {
    minHeight: 36,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 12,
    backgroundColor: visual.superficie,
    borderWidth: 1,
    borderColor: visual.borda,
  },
  barraDoPedido: {
    height: 48,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 16,
    borderRadius: visual.raio,
    backgroundColor: visual.superficie,
    borderWidth: 1,
    borderColor: visual.borda,
  },
  setaAberta: { transform: [{ rotate: '180deg' }] },
  barraTexto: { color: visual.texto, fontSize: 14, fontWeight: '600' },
  enviar: {
    minHeight: 52,
    borderRadius: visual.raio,
    backgroundColor: visual.acento,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 16,
  },
  enviarDesligado: { backgroundColor: visual.controle, borderWidth: 1, borderColor: visual.borda },
  enviarTexto: { color: visual.acentoTexto, fontSize: 16, fontWeight: '700' },
  enviarTextoDesligado: { color: visual.textoFraco },
  erroCartao: { marginHorizontal: 16, marginTop: 8 },
  escurecedor: { flex: 1, backgroundColor: 'rgba(21, 24, 33, 0.45)', justifyContent: 'center', padding: 20 },
  cartaoPendente: {
    backgroundColor: visual.superficie,
    borderColor: visual.borda,
    borderWidth: 1,
    borderRadius: visual.raio,
    padding: 18,
    gap: 12,
  },
  pendenteTitulo: { color: visual.texto, fontSize: 20, fontWeight: '800' },
  pendenteTexto: { color: visual.textoFraco, fontSize: 15, lineHeight: 21 },
  pendenteEnviar: {
    height: 52,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: visual.acento,
  },
  pendenteDescartar: {
    height: 52,
    borderRadius: 14,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: visual.ocupadaBorda,
    backgroundColor: visual.ocupadaFundo,
  },
  pendenteDescartarTexto: { color: visual.ocupadaTag, fontSize: 16, fontWeight: '700' },
  pendenteContinuar: { height: 44, alignItems: 'center', justifyContent: 'center' },
  pendenteContinuarTexto: { color: visual.textoFraco, fontSize: 15, fontWeight: '600' },
  erro: { color: cores.perigo, lineHeight: 21 },
});
