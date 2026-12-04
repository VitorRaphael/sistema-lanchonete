import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Modal, Pressable, StyleSheet, Text, View } from 'react-native';

import {
  PedidoTotemAceito,
  PreviaTotem,
  ProdutoDaVitrine,
  VitrineTotem,
} from '../../contrato';
import { Conexao, FalhaDoNucleo, fonteDaFotoTotem } from '../../nucleo';
import {
  cardapio as buscarCardapio,
  criarPedido,
  fotosDoCardapio,
  previa as buscarPrevia,
  sair as validarSaida,
  saude as consultarSaude,
  vitrineTotem,
} from '../../totem/api';
import {
  ItemDoCarrinho,
  adicionarAcompanhamentos,
  adicionarItem,
  alterarQuantidade,
  limparCarrinho,
  paraItensDoPedido,
  substituirLinha,
} from '../../totem/carrinho';
import { criarEnvioDoTotem } from '../../totem/envio';
import {
  INATIVIDADE_AVISO_MS,
  INATIVIDADE_CONFIRMADO_MS,
  INATIVIDADE_CONTAGEM_MS,
  INATIVIDADE_SAIDA_MS,
  POLL_SAUDE_FECHADO_MS,
  criarRelogioDeInatividade,
} from '../../totem/inatividade';
import { ativarQuiosque, desativarQuiosque } from '../../totem/quiosque';
import { TipoConsumoTotem, temaTotem } from '../../totem/tema';
import { deveSugerir, indexarProdutos, vitrineDoCardapio } from '../../totem/vitrine';
import { FonteDaFoto } from './FotoDoProduto';
import { TotemCardapio } from './TotemCardapio';
import { TotemConfirmado } from './TotemConfirmado';
import { TotemConsumo } from './TotemConsumo';
import { TotemFechado } from './TotemFechado';
import { TotemNome } from './TotemNome';
import { TotemRevisao } from './TotemRevisao';
import { TotemSaida } from './TotemSaida';
import { TotemSugestao } from './TotemSugestao';

/**
 * O fluxo do totem (2026-11-26, `docs/app-totem/vitrine-do-totem.md`):
 *
 *   início (local/levar) → cardápio → [sugestão] → revisão → nome → confirmado
 *
 * O nome foi para o fim: o cliente começa pelo cardápio, que é o que veio
 * fazer, e só digita quando o pedido já está montado.
 */

type Props = {
  conexao: Conexao;
  lojaInicial: string;
  aoFalhar: (falha: FalhaDoNucleo) => void;
  aoSair: () => void;
};

type EstadoBase =
  | { nome: 'carregando' }
  | { nome: 'fechado' }
  | { nome: 'inicio' }
  | { nome: 'cardapio' }
  // A sugestão do Finalizar: a fixa da vitrine.
  | { nome: 'sugestao'; titulo: string; subtitulo: string; produto_ids: number[] }
  | { nome: 'revisao'; previa: PreviaTotem }
  | { nome: 'nome'; previa: PreviaTotem }
  | { nome: 'enviando'; previa: PreviaTotem }
  | { nome: 'confirmado'; aceito: PedidoTotemAceito };

type Estado = EstadoBase | { nome: 'saida'; anterior: EstadoBase };

/** Onde o relógio de 90 s (com o aviso) vale. */
const COM_RELOGIO = new Set(['cardapio', 'sugestao', 'revisao', 'nome']);

function ehSemCaixaAberto(falha: unknown): boolean {
  return falha instanceof FalhaDoNucleo && falha.codigo === 'REGRA' && /caixa aberto/i.test(falha.message);
}

export function FluxoDoTotem({ conexao, lojaInicial, aoFalhar, aoSair }: Props) {
  const [loja, setLoja] = useState(lojaInicial);
  const [estado, setEstado] = useState<Estado>({ nome: 'carregando' });
  const [vitrine, setVitrine] = useState<VitrineTotem | null>(null);
  /** Só com Núcleo antigo (sem `/totem/vitrine`): as miniaturas em base64. */
  const [fotosAntigas, setFotosAntigas] = useState<Record<string, string> | null>(null);
  const [nomeCliente, setNomeCliente] = useState('');
  const [tipoConsumo, setTipoConsumo] = useState<TipoConsumoTotem>('LOCAL');
  const [carrinho, setCarrinho] = useState<ItemDoCarrinho[]>([]);
  const [erro, setErro] = useState<string | null>(null);
  const [carregandoPrevia, setCarregandoPrevia] = useState(false);
  const [verificandoSaida, setVerificandoSaida] = useState(false);
  const [erroSaida, setErroSaida] = useState<string | null>(null);
  const [aviso, setAviso] = useState(false);
  const [sessao, setSessao] = useState(0);

  const envioRef = useRef(criarEnvioDoTotem());
  const fotosCarregadasRef = useRef(false);
  const avisoRef = useRef(false);

  const produtos = useMemo(
    () => (vitrine ? indexarProdutos(vitrine) : new Map<number, ProdutoDaVitrine>()),
    [vitrine],
  );

  const fonteDaFoto: FonteDaFoto = useCallback(
    (produto) => {
      if (fotosAntigas) {
        const base64 = fotosAntigas[String(produto.id)];
        return base64 ? { uri: `data:image/jpeg;base64,${base64}` } : null;
      }
      return produto.foto ? fonteDaFotoTotem(conexao, produto.id, produto.foto) : null;
    },
    [conexao, fotosAntigas],
  );

  const mostrarAviso = useCallback((valor: boolean) => {
    avisoRef.current = valor;
    setAviso(valor);
  }, []);

  const voltarAoInicio = useCallback(() => {
    setNomeCliente('');
    setTipoConsumo('LOCAL');
    setCarrinho(limparCarrinho());
    setErro(null);
    mostrarAviso(false);
    envioRef.current.novoPedido();
    setSessao((n) => n + 1);
    setEstado({ nome: 'inicio' });
  }, [mostrarAviso]);

  const carregarCardapio = useCallback(async () => {
    try {
      const resposta = await vitrineTotem(conexao);
      if (resposta) {
        setFotosAntigas(null);
        setVitrine(resposta);
      } else {
        // Núcleo anterior à vitrine: categorias de `/cardapio`, sem adicional
        // nem combo, e as fotos pelo caminho antigo.
        setVitrine(vitrineDoCardapio(await buscarCardapio(conexao)));
        if (!fotosCarregadasRef.current) {
          fotosCarregadasRef.current = true;
          fotosDoCardapio(conexao)
            .then((res) => setFotosAntigas(res.fotos))
            .catch(() => {
              // Fotos são enfeite: falha não impede o totem de vender.
            });
        }
      }
      setEstado({ nome: 'inicio' });
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo && (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO')) {
        aoFalhar(falha);
        return;
      }
      setEstado({ nome: 'fechado' });
    }
  }, [conexao, aoFalhar]);

  // Modo quiosque: tela acesa, imersivo e paisagem enquanto o totem estiver ativo.
  useEffect(() => {
    void ativarQuiosque();
    return () => {
      void desativarQuiosque();
    };
  }, []);

  // Abertura: consulta /saude para saber se o caixa está aberto.
  useEffect(() => {
    let ativo = true;
    (async () => {
      try {
        const s = await consultarSaude(conexao.url);
        if (!ativo) return;
        if (s.loja) setLoja(s.loja);
        if (s.caixa_aberto === false) {
          setEstado({ nome: 'fechado' });
          return;
        }
        await carregarCardapio();
      } catch (falha) {
        if (!ativo) return;
        if (falha instanceof FalhaDoNucleo && falha.codigo === 'APP_VELHO') {
          aoFalhar(falha);
          return;
        }
        setEstado({ nome: 'fechado' });
      }
    })();
    return () => {
      ativo = false;
    };
  }, [conexao.url, carregarCardapio, aoFalhar]);

  // Em FECHADO: faz poll de /saude a cada 15 s.
  useEffect(() => {
    if (estado.nome !== 'fechado') return;
    const timer = setInterval(() => {
      consultarSaude(conexao.url)
        .then((s) => {
          if (s.loja) setLoja(s.loja);
          if (s.caixa_aberto) {
            void carregarCardapio();
          }
        })
        .catch(() => {
          // Sem rede: continua em FECHADO tentando no próximo ciclo.
        });
    }, POLL_SAUDE_FECHADO_MS);
    return () => clearInterval(timer);
  }, [estado.nome, conexao.url, carregarCardapio]);

  // Relógio de inatividade: 75 s calados + 15 s de aviso no pedido; 20 s na
  // confirmação e na saída.
  const relogioRef = useRef<ReturnType<typeof criarRelogioDeInatividade> | null>(null);
  useEffect(() => {
    relogioRef.current?.parar();
    if (COM_RELOGIO.has(estado.nome)) {
      const relogio = criarRelogioDeInatividade(INATIVIDADE_AVISO_MS, () => mostrarAviso(true));
      relogioRef.current = relogio;
      relogio.reiniciar();
      return () => relogio.parar();
    }
    if (estado.nome === 'confirmado') {
      const relogio = criarRelogioDeInatividade(INATIVIDADE_CONFIRMADO_MS, voltarAoInicio);
      relogioRef.current = relogio;
      relogio.reiniciar();
      return () => relogio.parar();
    }
    if (estado.nome === 'saida') {
      const anterior = estado.anterior;
      const relogio = criarRelogioDeInatividade(INATIVIDADE_SAIDA_MS, () => {
        setErroSaida(null);
        setEstado(anterior);
      });
      relogioRef.current = relogio;
      relogio.reiniciar();
      return () => relogio.parar();
    }
    relogioRef.current = null;
    return undefined;
  }, [estado, voltarAoInicio, mostrarAviso]);

  // O aviso: sem toque em 15 s, o pedido é descartado e o totem recomeça.
  useEffect(() => {
    if (!aviso) return;
    const relogio = criarRelogioDeInatividade(INATIVIDADE_CONTAGEM_MS, voltarAoInicio);
    relogio.reiniciar();
    return () => relogio.parar();
  }, [aviso, voltarAoInicio]);

  const registrarInteracao = useCallback(() => {
    relogioRef.current?.reiniciar();
    if (avisoRef.current) mostrarAviso(false);
  }, [mostrarAviso]);

  function mexeuNoCarrinho(mudar: (atual: ItemDoCarrinho[]) => ItemDoCarrinho[]) {
    setErro(null);
    envioRef.current.novoPedido();
    setCarrinho(mudar);
  }

  async function revisarPedido() {
    if (carrinho.length === 0 || carregandoPrevia) return;
    setErro(null);
    setCarregandoPrevia(true);
    try {
      const resposta = await buscarPrevia(conexao, paraItensDoPedido(carrinho));
      setEstado({ nome: 'revisao', previa: resposta });
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo && (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO')) {
        aoFalhar(falha);
        return;
      }
      if (ehSemCaixaAberto(falha)) {
        setCarrinho(limparCarrinho());
        envioRef.current.novoPedido();
        setEstado({ nome: 'fechado' });
        return;
      }
      setErro(falha instanceof FalhaDoNucleo ? falha.message : 'Não foi possível calcular o pedido.');
      setEstado({ nome: 'cardapio' });
    } finally {
      setCarregandoPrevia(false);
    }
  }

  /** A sugestão fixa da vitrine. */
  function sugestaoFixa(): Extract<EstadoBase, { nome: 'sugestao' }> | null {
    if (!vitrine || !deveSugerir(vitrine, carrinho)) return null;
    const secao = vitrine.secoes.find((s) => s.id === vitrine.sugestoes?.secao_id);
    return {
      nome: 'sugestao',
      titulo: secao?.nome.toLowerCase().startsWith('bebida') ? 'Que tal uma bebida?' : 'Que tal acompanhar?',
      subtitulo: 'Toque para colocar no pedido. Pode escolher mais de um.',
      produto_ids: vitrine.sugestoes?.produto_ids ?? [],
    };
  }

  /**
   * Finalizar: a sugestão fixa da vitrine (a dona escolhe a seção no caixa), ou
   * direto a revisão. A "oferta inteligente" do Sistema PDV não veio para a
   * lanchonete: a rota não existe no caixa.
   */
  async function finalizar() {
    if (carrinho.length === 0 || carregandoPrevia) return;
    setErro(null);
    const proximo = sugestaoFixa();
    if (proximo) {
      setEstado(proximo);
      return;
    }
    void revisarPedido();
  }

  async function confirmarPedido(previaAtual: PreviaTotem, nome: string) {
    setErro(null);
    setNomeCliente(nome);
    setEstado({ nome: 'enviando', previa: previaAtual });
    const chave = envioRef.current.chaveDaTentativa();
    try {
      const aceito = await criarPedido(conexao, chave, paraItensDoPedido(carrinho), {
        nome_cliente: nome || undefined,
        tipo_consumo: tipoConsumo,
      });
      envioRef.current.novoPedido();
      setCarrinho(limparCarrinho());
      setEstado({ nome: 'confirmado', aceito });
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo && (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO')) {
        aoFalhar(falha);
        return;
      }
      if (ehSemCaixaAberto(falha)) {
        setCarrinho(limparCarrinho());
        envioRef.current.novoPedido();
        setEstado({ nome: 'fechado' });
        return;
      }
      // Erro de rede ou regra: mantém a MESMA chave em envioRef para reenvio seguro.
      setErro(
        falha instanceof FalhaDoNucleo ? falha.message : 'Não foi possível enviar o pedido. Tente novamente.',
      );
      setEstado({ nome: 'nome', previa: previaAtual });
    }
  }

  async function confirmarSaida(senha: string) {
    setErroSaida(null);
    setVerificandoSaida(true);
    try {
      await validarSaida(conexao, senha);
      aoSair();
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo && (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO')) {
        aoFalhar(falha);
        return;
      }
      setErroSaida(falha instanceof FalhaDoNucleo ? falha.message : 'Senha inválida.');
    } finally {
      setVerificandoSaida(false);
    }
  }

  function abrirSaida(anterior: EstadoBase) {
    setErroSaida(null);
    mostrarAviso(false);
    setEstado({ nome: 'saida', anterior });
  }

  const tela = (() => {
    if (estado.nome === 'carregando') {
      return (
        <View style={estilos.centro}>
          <ActivityIndicator color={temaTotem.laranja} size="large" />
          <Text style={estilos.carregando}>Abrindo totem...</Text>
        </View>
      );
    }

    if (estado.nome === 'fechado') {
      return <TotemFechado loja={loja} aoPedirSaida={() => abrirSaida(estado)} />;
    }

    if (estado.nome === 'saida') {
      return (
        <TotemSaida
          erro={erroSaida}
          verificando={verificandoSaida}
          aoConfirmar={(senha) => void confirmarSaida(senha)}
          aoCancelar={() => {
            setErroSaida(null);
            setEstado(estado.anterior);
          }}
          aoInteragir={registrarInteracao}
        />
      );
    }

    if (!vitrine) {
      return <TotemFechado loja={loja} aoPedirSaida={() => abrirSaida({ nome: 'fechado' })} />;
    }

    if (estado.nome === 'inicio') {
      return (
        <TotemConsumo
          key={sessao}
          loja={loja}
          aoEscolher={(tipo) => {
            setTipoConsumo(tipo);
            setEstado({ nome: 'cardapio' });
          }}
          aoInteragir={registrarInteracao}
          aoPedirSaida={() => abrirSaida(estado)}
        />
      );
    }

    if (estado.nome === 'confirmado') {
      return (
        <TotemConfirmado
          nomeCliente={nomeCliente}
          tipoConsumo={tipoConsumo}
          aceito={estado.aceito}
          aoNovoPedido={voltarAoInicio}
          aoPedirSaida={() => abrirSaida(estado)}
        />
      );
    }

    if (estado.nome === 'sugestao') {
      const sugeridos = estado.produto_ids
        .map((id) => produtos.get(id))
        .filter((p): p is ProdutoDaVitrine => p !== undefined);
      return (
        <TotemSugestao
          titulo={estado.titulo}
          subtitulo={estado.subtitulo}
          sugeridos={sugeridos}
          carrinho={carrinho}
          fonteDaFoto={fonteDaFoto}
          carregando={carregandoPrevia}
          aoAdicionar={(id) => mexeuNoCarrinho((atual) => adicionarItem(atual, id))}
          aoContinuar={() => void revisarPedido()}
          aoInteragir={registrarInteracao}
          aoPedirSaida={() => abrirSaida(estado)}
        />
      );
    }

    if (estado.nome === 'revisao') {
      return (
        <TotemRevisao
          nomeCliente=""
          tipoConsumo={tipoConsumo}
          previa={estado.previa}
          enviando={false}
          erro={null}
          textoConfirmar="Continuar →"
          labelConfirmar="Continuar para o nome"
          aoVoltar={() => {
            setErro(null);
            setEstado({ nome: 'cardapio' });
          }}
          aoConfirmar={() => setEstado({ nome: 'nome', previa: estado.previa })}
          aoInteragir={registrarInteracao}
          aoPedirSaida={() => abrirSaida(estado)}
        />
      );
    }

    if (estado.nome === 'nome' || estado.nome === 'enviando') {
      const previaAtual = estado.previa;
      return (
        <TotemNome
          key={`nome-${sessao}`}
          loja={loja}
          nomeInicial={nomeCliente}
          textoBotao="Confirmar pedido ✓"
          labelBotao="Confirmar pedido"
          enviando={estado.nome === 'enviando'}
          erro={erro}
          aoVoltar={() => {
            setErro(null);
            setEstado({ nome: 'revisao', previa: previaAtual });
          }}
          aoAvancar={(nome) => void confirmarPedido(previaAtual, nome)}
          aoInteragir={registrarInteracao}
          aoPedirSaida={() => abrirSaida(estado)}
        />
      );
    }

    return (
      <TotemCardapio
        tipoConsumo={tipoConsumo}
        vitrine={vitrine}
        produtos={produtos}
        fonteDaFoto={fonteDaFoto}
        carrinho={carrinho}
        erro={erro}
        carregandoPrevia={carregandoPrevia}
        aoAdicionar={(id, adicionais, observacao, acompanhamentos) =>
          mexeuNoCarrinho((atual) =>
            adicionarAcompanhamentos(adicionarItem(atual, id, adicionais, observacao), acompanhamentos),
          )
        }
        aoSubstituir={(indice, id, adicionais, observacao) =>
          mexeuNoCarrinho((atual) => substituirLinha(atual, indice, id, adicionais, observacao))
        }
        aoAlterarQuantidade={(indice, delta) =>
          mexeuNoCarrinho((atual) => alterarQuantidade(atual, indice, delta))
        }
        aoLimpar={() => mexeuNoCarrinho(() => limparCarrinho())}
        aoFinalizar={() => void finalizar()}
        aoInteragir={registrarInteracao}
        aoPedirSaida={() => abrirSaida({ nome: 'cardapio' })}
      />
    );
  })();

  return (
    <View style={estilos.raiz}>
      {tela}
      {aviso ? <AvisoDeInatividade aoContinuar={registrarInteracao} /> : null}
    </View>
  );
}

function AvisoDeInatividade({ aoContinuar }: { aoContinuar: () => void }) {
  const [restam, setRestam] = useState(Math.round(INATIVIDADE_CONTAGEM_MS / 1000));
  useEffect(() => {
    const timer = setInterval(() => setRestam((n) => Math.max(n - 1, 0)), 1000);
    return () => clearInterval(timer);
  }, []);
  // `Modal`, e não uma View por cima: a folha do produto também é Modal, e o
  // aviso precisa aparecer na frente dela.
  return (
    <Modal visible transparent animationType="fade" onRequestClose={aoContinuar}>
      <View style={estilos.fundoAviso} onTouchStart={aoContinuar}>
        <View style={estilos.cartaoAviso}>
          <Text style={estilos.tituloAviso}>Ainda está aí?</Text>
          <Text style={estilos.textoAviso}>{`O pedido vai recomeçar em ${restam} s.`}</Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Continuar meu pedido"
            onPress={aoContinuar}
            style={estilos.botaoAviso}
          >
            <Text style={estilos.textoBotaoAviso}>Continuar meu pedido</Text>
          </Pressable>
        </View>
      </View>
    </Modal>
  );
}

const estilos = StyleSheet.create({
  raiz: { flex: 1 },
  centro: {
    flex: 1,
    backgroundColor: temaTotem.fundo,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 16,
  },
  carregando: {
    color: temaTotem.textoSecundario,
    fontSize: 20,
    fontWeight: '700',
  },
  fundoAviso: {
    flex: 1,
    backgroundColor: 'rgba(21, 24, 33, 0.6)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  cartaoAviso: {
    width: 560,
    backgroundColor: temaTotem.superficie,
    borderRadius: 28,
    padding: 32,
    alignItems: 'center',
    gap: 16,
  },
  tituloAviso: { color: temaTotem.texto, fontSize: 36, fontWeight: '900' },
  textoAviso: {
    color: temaTotem.textoSecundario,
    fontSize: 22,
    fontWeight: '700',
  },
  botaoAviso: {
    alignSelf: 'stretch',
    minHeight: 80,
    borderRadius: 22,
    backgroundColor: temaTotem.laranja,
    alignItems: 'center',
    justifyContent: 'center',
  },
  textoBotaoAviso: { color: '#FFFFFF', fontSize: 24, fontWeight: '900' },
});
