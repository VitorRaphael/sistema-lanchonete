/**
 * A casca do app do dono: conteúdo em tema creme claro + barra de abas fixa
 * embaixo com quatro abas (2026-11-25): Visão Geral, Bater Pedidos, Avisos e
 * Menu. A aba Avisos mostra quantos ainda não foram vistos.
 *
 * A navegação segue como estado local aqui, no mesmo espírito do `App.tsx`
 * (sem Expo Router; ver `mobile/README.md`). As ferramentas que não ficam na
 * barra (Vendas, Financeiro, Produtos, Funcionários, Desempenho, Horários)
 * abrem pelo Menu ou pelos atalhos da Visão Geral, com uma barra de "Voltar"
 * no topo e a aba Menu acesa.
 *
 * O "Bater Pedidos", depois de aberto uma vez, continua montado (escondido)
 * quando o dono troca de aba: um pedido anotado pela metade não se perde.
 *
 * O nome da loja vem do PDV (Configurações → nome da loja, publicado no
 * `metricas/painel`). Sem nome cadastrado, aparece o código da loja na nuvem.
 */

import { ReactNode, useState } from 'react';
import { Platform, StyleSheet, Text, View } from 'react-native';

import { ABAS_DA_BARRA, IdDaAba, IdDaFerramenta, abaDaFerramenta } from '../dono/menu';
import type { Conectado } from '../dono/redeLocal';
import { AvisosTela } from './AvisosTela';
import { EstoqueTela } from './EstoqueTela';
import { CarregarAvisos, useAvisos } from './useAvisos';
import { FotosDoCardapio } from '../dono/fotos';
import { EstadoDasMetricas } from '../dono/metricas';
import { FotosContexto, LojaContexto } from './PecasDoDono';
import { cores } from '../dono/tema';
import { ResultadoDasVendas } from '../dono/vendas';
import { Toque } from '../ui';
import { CaixaTela } from './CaixaTela';
import { CarregarConsumo } from './ConsumoAba';
import { DesempenhoTela } from './DesempenhoTela';
import { HorariosTela } from './HorariosTela';
import { Icone } from './Icone';
import { MaisTela } from './MaisTela';
import { ProdutosTela } from './ProdutosTela';
import type { CanalDaQuitacao } from './QuitarTela';
import type { CarregarDias } from './useDiasDoMes';
import type { CarregarMetrica } from './useMetricaDoPeriodo';
import { VendasTela } from './VendasTela';
import { EstadoDoInicio, VisaoGeralTela } from './VisaoGeralTela';

export type { EstadoDoInicio };

type Props = {
  /** A conta do dono: a senha de confirmação da quitação é guardada por ela. */
  uid: string;
  email: string;
  estado: EstadoDoInicio;
  metricas: EstadoDasMetricas;
  /** Lê as vendas de um dia; `null` enquanto a conta não está ligada a uma loja. */
  carregarVendas: ((dia: string) => Promise<ResultadoDasVendas>) | null;
  /** Lê os documentos de métricas de vários dias; `null` enquanto a conta não está ligada a uma loja. */
  carregarDias?: CarregarDias | null;
  /** Lê UM documento de métricas pelo id (`dia-…`, `semana-…`, `mes-…`); `null` enquanto a conta não está ligada a uma loja. */
  carregarMetrica?: CarregarMetrica | null;
  /** Lê o consumo de funcionário de vários meses; `null` enquanto a conta não está ligada a uma loja. */
  carregarConsumo?: CarregarConsumo | null;
  /** Enviar e acompanhar pedidos de quitação; `null` enquanto a conta não está ligada a uma loja. */
  canalDaQuitacao: CanalDaQuitacao | null;
  /** "Bater Pedidos": acha a chave da rede local e testa no caixa; `null` enquanto a conta não está ligada a uma loja. */
  conectarNaLoja?: (() => Promise<Conectado>) | null;
  /** Lê os avisos da loja; `null` enquanto a conta não está ligada a uma loja. */
  carregarAvisos?: CarregarAvisos | null;
  aoRecarregar: () => void;
  aoSair: () => void;
  /** A aba em que a casca abre (padrão: Visão Geral). */
  telaInicial?: IdDaFerramenta | 'mais';
  /** O "hoje" da tela; só os testes passam, para não dependerem do relógio. */
  hoje?: Date;
  /** As fotos do cardápio (nome → imagem), publicadas pelo PDV; vazio enquanto não chegam. */
  fotos?: FotosDoCardapio;
};

type TelaAberta = IdDaFerramenta | 'mais';

type Aberta = {
  tela: TelaAberta;
  visaoDePessoas?: 'consumo' | 'atendentes';
  /** Para onde o botão Voltar leva nas subtelas abertas a partir de outra tela. */
  voltarPara?: { tela: TelaAberta; rotulo: string };
};

export function DonoCasca({
  uid,
  email,
  estado,
  metricas,
  carregarVendas,
  carregarDias = null,
  carregarMetrica = null,
  carregarConsumo = null,
  canalDaQuitacao,
  conectarNaLoja = null,
  carregarAvisos = null,
  aoRecarregar,
  aoSair,
  telaInicial = 'inicio',
  hoje: hojeDoTeste,
  fotos = {},
}: Props) {
  const [aberta, setAberta] = useState<Aberta>({ tela: telaInicial });
  const [hoje] = useState(() => hojeDoTeste ?? new Date());
  const restauranteId = estado.nome === 'pronto' ? estado.restauranteId : null;
  const avisos = useAvisos(restauranteId, carregarAvisos);
  const semBarra = false;
  const abrir = (tela: TelaAberta, voltarPara?: { tela: TelaAberta; rotulo: string }) => {
    // Abrir os Avisos relê: é para isso que o dono foi até lá.
    if (tela === 'avisos' && aberta.tela !== 'avisos') void avisos.recarregar();
    setAberta({ tela, voltarPara });
  };
  const abaAcesa: IdDaAba = aberta.tela === 'mais' ? 'mais' : abaDaFerramenta(aberta.tela);
  const loja =
    (metricas.nome === 'pronto' ? metricas.painel?.loja : null) ??
    (estado.nome === 'pronto' ? estado.restauranteId : null) ??
    'Sua loja';

  const destinoVoltar = aberta.voltarPara ?? { tela: 'mais' as const, rotulo: 'Menu' };

  return (
    <FotosContexto.Provider value={fotos}>
      <LojaContexto.Provider value={loja}>
        <View style={estilos.tela}>
          <View style={estilos.conteudo}>
            {aberta.tela === 'inicio' ? (
              <VisaoGeralTela
                estado={estado}
                metricas={metricas}
                aoRecarregar={aoRecarregar}
                aoAbrir={(id) =>
                  abrir(
                    id,
                    ABAS_DA_BARRA.some((a) => a.id === id) ? undefined : { tela: 'inicio', rotulo: 'Visão Geral' },
                  )
                }
              />
            ) : null}
            {aberta.tela === 'estoque' ? <EstoqueTela /> : null}
            {aberta.tela === 'avisos' ? <AvisosTela avisos={avisos} /> : null}
            {aberta.tela === 'caixa' ? (
              <ComVoltar aoVoltar={() => abrir(destinoVoltar.tela)} rotulo={destinoVoltar.rotulo}>
                <CaixaTela carregarDias={carregarDias} hoje={hoje} />
              </ComVoltar>
            ) : null}
            {aberta.tela === 'vendas' ? (
              <ComVoltar aoVoltar={() => abrir(destinoVoltar.tela)} rotulo={destinoVoltar.rotulo}>
                <VendasTela carregar={carregarVendas} carregarDias={carregarDias} carregarMetrica={carregarMetrica} hoje={hoje} />
              </ComVoltar>
            ) : null}
            {aberta.tela === 'produtos' ? (
              <ComVoltar aoVoltar={() => abrir(destinoVoltar.tela)} rotulo={destinoVoltar.rotulo}>
                <ProdutosTela carregarDias={carregarDias} carregarMetrica={carregarMetrica} hoje={hoje} />
              </ComVoltar>
            ) : null}
            {aberta.tela === 'desempenho' ? (
              <ComVoltar aoVoltar={() => abrir(destinoVoltar.tela)} rotulo={destinoVoltar.rotulo}>
                <DesempenhoTela
                  metricas={metricas}
                  aoAbrirHorarios={() => abrir('horarios', { tela: 'desempenho', rotulo: 'Desempenho' })}
                />
              </ComVoltar>
            ) : null}
            {aberta.tela === 'mais' ? (
              <MaisTela
                metricas={metricas}
                email={email}
                aoAbrirFerramenta={(id) => abrir(id, { tela: 'mais', rotulo: 'Menu' })}
                aoAbrirHorarios={() => abrir('horarios', { tela: 'mais', rotulo: 'Menu' })}
                aoSair={aoSair}
              />
            ) : null}
            {aberta.tela === 'horarios' ? (
              <ComVoltar aoVoltar={() => abrir(destinoVoltar.tela)} rotulo={destinoVoltar.rotulo}>
                <HorariosTela metricas={metricas} />
              </ComVoltar>
            ) : null}
          </View>

          {semBarra ? null : (
            <View style={estilos.barra} accessibilityRole="tablist">
              {ABAS_DA_BARRA.map((aba) => {
                const acesa = aba.id === abaAcesa;
                return (
                  <Toque
                    key={aba.id}
                    accessibilityRole="tab"
                    accessibilityLabel={aba.rotulo}
                    accessibilityState={{ selected: acesa }}
                    onPress={() => abrir(aba.id)}
                    style={estilos.aba}
                  >
                    <View>
                      <Icone
                        nome={aba.icone}
                        cor={acesa ? cores.douradoAba : cores.textoFraco}
                        tamanho={23}
                        espessura={acesa ? 2.1 : 1.7}
                      />
                      {aba.id === 'avisos' && avisos.naoVistos > 0 ? (
                        <View style={estilos.contagem} accessibilityLabel={`${avisos.naoVistos} avisos não vistos`}>
                          <Text style={estilos.contagemTexto}>{avisos.naoVistos > 99 ? '99+' : avisos.naoVistos}</Text>
                        </View>
                      ) : null}
                    </View>
                    <Text style={[estilos.abaRotulo, acesa && estilos.abaRotuloAceso]} numberOfLines={1}>
                      {aba.rotulo}
                    </Text>
                  </Toque>
                );
              })}
            </View>
          )}
        </View>
      </LojaContexto.Provider>
    </FotosContexto.Provider>
  );
}

/** O "voltar" das subtelas abertas pelo Menu ou pelo Dashboard. */
function ComVoltar({ aoVoltar, children, rotulo = 'Menu' }: { aoVoltar: () => void; children: ReactNode; rotulo?: string }) {
  return (
    <View style={estilos.conteudo}>
      <Toque accessibilityRole="button" accessibilityLabel={`Voltar para ${rotulo}`} onPress={aoVoltar} hitSlop={10} style={estilos.voltar}>
        <Icone nome="voltar" cor={cores.destaque} tamanho={18} espessura={2.2} />
        <Text style={estilos.voltarTexto}>{rotulo}</Text>
      </Toque>
      <View style={estilos.conteudo}>{children}</View>
    </View>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: cores.fundo },
  conteudo: { flex: 1 },
  escondido: { display: 'none' },
  contagem: {
    position: 'absolute',
    top: -6,
    right: -12,
    minWidth: 18,
    height: 18,
    borderRadius: 9,
    paddingHorizontal: 4,
    backgroundColor: cores.perigo,
    alignItems: 'center',
    justifyContent: 'center',
  },
  contagemTexto: { color: '#FFFFFF', fontSize: 10.5, fontWeight: '800' },
  voltar: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 16,
    paddingTop: 10,
    paddingBottom: 2,
    minHeight: 40,
  },
  voltarTexto: { color: cores.destaque, fontSize: 15, fontWeight: '700' },

  barra: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: cores.superficie,
    borderTopWidth: 1,
    borderTopColor: cores.borda,
    paddingTop: 8,
    paddingBottom: 10,
    paddingHorizontal: 8,
    ...Platform.select({
      ios: {
        shadowColor: cores.sombra,
        shadowOffset: { width: 0, height: -2 },
        shadowOpacity: 0.05,
        shadowRadius: 8,
      },
      android: {
        elevation: 8,
      },
      default: {},
    }),
  },
  aba: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
    minHeight: 48,
  },
  abaRotulo: { color: cores.textoFraco, fontSize: 11.5, fontWeight: '500' },
  abaRotuloAceso: { color: cores.douradoAba, fontWeight: '700' },
});
