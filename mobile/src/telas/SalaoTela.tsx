/**
 * O salão: a mesma grade de mesas que está no balcão, no bolso do garçom.
 *
 * As cores são as do PDV de propósito (Vermelho Ferrari na ocupada, ver
 * `cores.ts`): quem olha a tela do caixa e quem olha o celular têm que estar
 * vendo a mesma coisa, ou o salão passa a ter duas verdades.
 *
 * O total de cada mesa é escrito como veio — string, sem conta nenhuma no app
 * (regra 1 do contrato).
 *
 * Não há atualização automática: o app **pergunta quando precisa** (o contrato
 * v1 não tem WebSocket nem push). Puxar para baixo recarrega, e voltar de um
 * pedido recarrega — que são os dois momentos em que o salão mudou.
 *
 * O botão "Totem" abre pela direita o painel dos pedidos do totem aguardando
 * pagamento (B2.3, **temporário** até o totem ter API de pagamento própria).
 * Tocar num pedido abre o MESMO `PagamentoTela` da mesa, aqui dentro, para não
 * mexer na navegação do `App.tsx`; voltar ou concluir reabre o painel, que relê.
 *
 * O topo diz quem está atendendo neste celular ("Atendente: Fulano · trocar",
 * B2.2): é com esse nome que os pedidos saem. "trocar" volta à lista do App.
 */

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  Image,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import { cores } from '../cores';
import { ComandaDoTotem, MesaDoSalao } from '../contrato';
import { Conexao, FalhaDoNucleo, mesas as buscarMesas } from '../nucleo';
import { Cartao, Toque } from '../ui';
import { PagamentoTela } from './PagamentoTela';
import { PainelDoTotem } from './PainelDoTotem';
import { IconeSair, numerosTabulares, visual } from './visualAtendente';

type Filtro = 'todas' | 'livres' | 'ocupadas';

type Props = {
  conexao: Conexao;
  loja: string;
  aoEscolherMesa: (mesa: MesaDoSalao) => void;
  aoFalhar: (falha: FalhaDoNucleo) => void;
  /** Desparear este aparelho do caixa (o antigo botão de rodapé). Sem ele (app do dono), não há ícone de sair. */
  aoDesconectar?: () => void;
  /** O nome de quem está atendendo neste celular (B2.2). */
  atendente: string;
  /** Volta à lista "Quem está atendendo?". Sem ele (app do dono), não há "trocar". */
  aoTrocarAtendente?: () => void;
  /** Muda quando algo aconteceu lá fora (um pedido foi enviado) e o salão
   * precisa ser lido de novo. */
  recarregarEm?: number;
};

const COLUNAS = 6;

export function SalaoTela({
  conexao,
  loja,
  aoEscolherMesa,
  aoFalhar,
  aoDesconectar,
  atendente,
  aoTrocarAtendente,
  recarregarEm,
}: Props) {
  const [salao, setSalao] = useState<MesaDoSalao[] | null>(null);
  // Nasce `true`: a primeira leitura começa junto com a tela, e marcar isso
  // dentro do efeito seria `setState` síncrono no corpo dele — o que dispara
  // uma segunda renderização à toa e o lint do React reprova.
  const [recarregando, setRecarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<Filtro>('todas');
  const [painelDoTotem, setPainelDoTotem] = useState(false);
  /** O pedido do totem em pagamento, com o aviso da pré-conta (ou `null`). */
  const [pagandoTotem, setPagandoTotem] = useState<{
    pedido: ComandaDoTotem;
    avisoDaPreConta: string | null;
  } | null>(null);

  /** A leitura em si. Todo `setState` daqui acontece DEPOIS do `await`. */
  const buscar = useCallback(async () => {
    try {
      const resposta = await buscarMesas(conexao);
      setSalao(resposta.mesas);
      // O erro é limpo no sucesso, e não antes de tentar: limpar antes seria
      // mais um `setState` síncrono, e a tela pisca sem motivo.
      setErro(null);
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo) {
        // Token caído (o dono gerou um QR novo) não é erro de tela: é fim do
        // pareamento, e quem trata é o App, mandando de volta para o QR.
        if (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO') {
          aoFalhar(falha);
          return;
        }
        setErro(falha.message);
      } else {
        setErro('Não foi possível ler o salão.');
      }
    } finally {
      setRecarregando(false);
    }
  }, [conexao, aoFalhar]);

  /** O gesto de puxar para baixo: aí sim a roda aparece antes da resposta. */
  const carregar = useCallback(() => {
    setRecarregando(true);
    buscar();
  }, [buscar]);

  useEffect(() => {
    // Dentro de uma função assíncrona, e não solto no corpo do efeito: é a
    // forma que a regra do React pede quando o `setState` vem de fora (aqui,
    // da resposta do Núcleo). Chamado solto, o analisador conta o `setState`
    // do `buscar` como se fosse síncrono.
    void (async () => {
      await buscar();
    })();
  }, [buscar, recarregarEm]);

  const visiveis = useMemo(() => {
    const todas = salao ?? [];
    return filtro === 'todas'
      ? todas
      : todas.filter((m) => (m.status === 'OCUPADA') === (filtro === 'ocupadas'));
  }, [salao, filtro]);

  if (pagandoTotem !== null) {
    const voltarAoPainel = () => {
      setPagandoTotem(null);
      setPainelDoTotem(true);
    };
    return (
      <PagamentoTela
        conexao={conexao}
        comandaId={pagandoTotem.pedido.id}
        numeroDaMesa={null}
        numeroDoTotem={pagandoTotem.pedido.numero}
        avisoDaPreConta={pagandoTotem.avisoDaPreConta}
        aoVoltar={voltarAoPainel}
        aoConcluir={voltarAoPainel}
        // Pedido do totem não ocupa mesa: a grade não muda, e o painel relê ao reabrir.
        aoMudar={() => undefined}
        aoFalhar={aoFalhar}
      />
    );
  }

  if (salao === null && recarregando) {
    return (
      <View style={[estilos.tela, estilos.centro]}>
        <ActivityIndicator color={cores.acento} size="large" />
      </View>
    );
  }

  return (
    <View style={estilos.tela}>
      <View style={estilos.cabecalho}>
        <View style={estilos.topoLinha}>
          <Image
            source={require('../../assets/logo.png')}
            resizeMode="contain"
            accessibilityLabel={loja}
            accessibilityIgnoresInvertColors
            style={estilos.logo}
          />
          {aoDesconectar ? (
            <Toque
              accessibilityRole="button"
              accessibilityLabel="Desconectar deste caixa"
              onPress={aoDesconectar}
              hitSlop={8}
              style={estilos.sair}
            >
              <IconeSair cor={visual.textoFraco} tamanho={26} />
            </Toque>
          ) : null}
        </View>

        <View style={estilos.atendendo}>
          <Text style={estilos.atendendoTexto} numberOfLines={1}>
            {'Atendente: '}
            <Text style={estilos.atendendoNome}>{atendente}</Text>
          </Text>
          {aoTrocarAtendente ? (
            <>
              <Text style={estilos.atendendoTexto}>·</Text>
              <Toque
                accessibilityRole="button"
                accessibilityLabel="Trocar quem está atendendo"
                onPress={aoTrocarAtendente}
                hitSlop={12}
              >
                <Text style={estilos.trocar}>trocar</Text>
              </Toque>
            </>
          ) : null}
        </View>

        <Text accessibilityRole="header" style={estilos.titulo}>
          Salão
        </Text>

        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={estilos.filtros}
        >
          <PilulaDoTopo rotulo="Todas" ativa={filtro === 'todas'} aoTocar={() => setFiltro('todas')} />
          <PilulaDoTopo rotulo="Livres" ativa={filtro === 'livres'} aoTocar={() => setFiltro('livres')} />
          <PilulaDoTopo
            rotulo="Ocupadas"
            ativa={filtro === 'ocupadas'}
            perigo
            aoTocar={() => setFiltro('ocupadas')}
          />
          <PilulaDoTopo
            rotulo="Totem"
            ativa={false}
            nome="Abrir pedidos do totem"
            aoTocar={() => setPainelDoTotem(true)}
          />
        </ScrollView>
      </View>

      {erro ? (
        <Cartao tom="perigo" style={estilos.erroCartao}>
          <Text style={estilos.erro}>{erro}</Text>
        </Cartao>
      ) : null}

      <FlatList
        data={comEnchimento(visiveis)}
        keyExtractor={(mesa) => String(mesa.id)}
        numColumns={COLUNAS}
        columnWrapperStyle={estilos.linha}
        removeClippedSubviews
        contentContainerStyle={estilos.grade}
        refreshControl={
          <RefreshControl
            refreshing={recarregando}
            onRefresh={carregar}
            tintColor={cores.acento}
            colors={[cores.acento]}
          />
        }
        ListEmptyComponent={
          !recarregando ? (
            <Text style={estilos.vazio}>
              {filtro === 'todas'
                ? 'Nenhuma mesa cadastrada no caixa. Puxe para baixo para tentar de novo.'
                : 'Nenhuma mesa neste filtro.'}
            </Text>
          ) : undefined
        }
        renderItem={({ item }) =>
          item.id < 0 ? (
            <View style={estilos.enchimento} />
          ) : (
            <CartaoDeMesa mesa={item} aoTocar={aoEscolherMesa} />
          )
        }
      />

      <PainelDoTotem
        conexao={conexao}
        aberto={painelDoTotem}
        aoFechar={() => setPainelDoTotem(false)}
        aoPagar={(pedido, avisoDaPreConta) => {
          setPainelDoTotem(false);
          setPagandoTotem({ pedido, avisoDaPreConta });
        }}
        aoFalhar={aoFalhar}
      />
    </View>
  );
}

/** A última linha da grade de 6 colunas não pode esticar os cartões que sobram. */
function comEnchimento(mesas: MesaDoSalao[]): MesaDoSalao[] {
  const sobra = (COLUNAS - (mesas.length % COLUNAS)) % COLUNAS;
  const vazias: MesaDoSalao[] = Array.from({ length: sobra }, (_, i) => ({
    id: -(i + 1),
    numero: 0,
    status: 'LIVRE',
    comanda_id: null,
    total: '0,00',
  }));
  return [...mesas, ...vazias];
}

/** A pílula de filtro do topo: laranja quando ativa; "Ocupadas" tem o texto vermelho. */
function PilulaDoTopo({
  rotulo,
  ativa,
  aoTocar,
  perigo = false,
  nome,
}: {
  rotulo: string;
  ativa: boolean;
  aoTocar: () => void;
  perigo?: boolean;
  nome?: string;
}) {
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={nome ?? rotulo}
      accessibilityState={{ selected: ativa }}
      vibrar={false}
      onPress={aoTocar}
      style={[estilos.filtro, ativa && estilos.filtroAtivo]}
    >
      <Text
        numberOfLines={1}
        style={[estilos.filtroTexto, perigo && estilos.filtroTextoPerigo, ativa && estilos.filtroTextoAtivo]}
      >
        {rotulo}
      </Text>
    </Toque>
  );
}

function CartaoDeMesa({
  mesa,
  aoTocar,
}: {
  mesa: MesaDoSalao;
  aoTocar: (mesa: MesaDoSalao) => void;
}) {
  const ocupada = mesa.status === 'OCUPADA';
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={ocupada ? `Mesa ${mesa.numero}, ocupada` : `Mesa ${mesa.numero}, livre`}
      style={[estilos.cartao, ocupada && estilos.cartaoOcupado]}
      onPress={() => aoTocar(mesa)}
    >
      {/* "01": o número com dois dígitos, para a grade ficar alinhada. */}
      <Text style={[estilos.numero, ocupada && estilos.numeroOcupado, numerosTabulares]}>
        {String(mesa.numero).padStart(2, '0')}
      </Text>
      {/* O salão só diz quem está livre e quem está ocupada, como o PDV: sem valor. */}
      <Text style={[estilos.situacao, ocupada && estilos.situacaoOcupada]} numberOfLines={1}>
        {ocupada ? 'ocupada' : 'livre'}
      </Text>
    </Toque>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: visual.fundo },
  centro: { justifyContent: 'center', alignItems: 'center' },
  cabecalho: {
    paddingTop: 12,
    paddingHorizontal: 16,
    borderBottomWidth: 1,
    borderBottomColor: visual.borda,
    backgroundColor: visual.fundo,
  },
  topoLinha: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  logo: { width: 132, height: 52 },
  sair: { width: 40, height: 40, alignItems: 'center', justifyContent: 'center' },
  atendendo: { flexDirection: 'row', alignItems: 'center', gap: 6, paddingTop: 6 },
  atendendoTexto: { color: visual.textoFraco, fontSize: 15, flexShrink: 1 },
  atendendoNome: { color: visual.texto, fontWeight: '700' },
  trocar: { color: visual.acentoDestaque, fontSize: 15, fontWeight: '800' },
  titulo: { color: visual.texto, fontSize: 32, fontWeight: '900', paddingTop: 12 },
  filtros: { alignItems: 'center', gap: 10, paddingTop: 12, paddingBottom: 14 },
  filtro: {
    height: 44,
    paddingHorizontal: 22,
    justifyContent: 'center',
    borderRadius: 999,
    backgroundColor: visual.controle,
    borderWidth: 1,
    borderColor: visual.borda,
    flexShrink: 0,
  },
  filtroAtivo: { backgroundColor: visual.acento, borderColor: visual.acento },
  filtroTexto: { color: visual.textoFraco, fontSize: 18, fontWeight: '700' },
  filtroTextoPerigo: { color: visual.ocupadaTag },
  filtroTextoAtivo: { color: visual.acentoTexto },
  enchimento: { flex: 1 },
  erroCartao: { marginHorizontal: 14, marginTop: 8 },
  grade: { paddingHorizontal: 14, paddingTop: 14, paddingBottom: 28 },
  linha: { gap: 8 },
  cartao: {
    flex: 1,
    marginBottom: 8,
    minHeight: 74,
    borderRadius: 16,
    paddingVertical: 8,
    paddingHorizontal: 2,
    backgroundColor: visual.cartao,
    borderWidth: 1.5,
    borderColor: visual.livreBorda,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
  },
  cartaoOcupado: {
    backgroundColor: visual.ocupadaFundo,
    borderColor: visual.ocupadaBorda,
  },
  numero: { color: visual.texto, fontSize: 24, fontWeight: '800' },
  numeroOcupado: { color: visual.ocupadaTexto },
  situacao: { color: visual.livre, fontSize: 13, fontWeight: '500' },
  situacaoOcupada: { color: visual.ocupadaTag },
  vazio: { color: cores.textoFraco, padding: 24, textAlign: 'center', lineHeight: 21 },
  erro: { color: cores.perigo, lineHeight: 21 },
});
