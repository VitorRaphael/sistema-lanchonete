/**
 * A aba Menu: hub completo das ferramentas da loja (Produtos, Funcionários,
 * Desempenho, Horários), resumo da equipe com atalho para Consumo em aberto,
 * gráfico de horários de pico e conta/saída.
 */

import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { horaEmTexto } from '../dono/horarios';
import { IdDaFerramenta } from '../dono/menu';
import { EstadoDasMetricas, HoraDoMovimento, formatarReais } from '../dono/metricas';
import { cores } from '../dono/tema';
import { Toque } from '../ui';
import { Icone, NomeDoIcone } from './Icone';
import {
  Avatar,
  Carregando,
  CartaoBranco,
  ErroDeLeitura,
  LinhaDaLista,
  Medalhao,
  Secao,
  TituloDaTela,
  textos,
} from './PecasDoDono';

type Props = {
  metricas: EstadoDasMetricas;
  email: string;
  aoAbrirFerramenta: (id: IdDaFerramenta) => void;
  aoAbrirHorarios: () => void;
  aoSair: () => void;
};

const ATALHOS_DO_MENU: readonly {
  id: IdDaFerramenta;
  rotulo: string;
  descricao: string;
  icone: NomeDoIcone;
  corFundo: string;
  corIcone: string;
}[] = [
  {
    id: 'vendas',
    rotulo: 'Vendas',
    descricao: 'Todas as vendas do dia, com itens e pagamentos',
    icone: 'tendencia',
    corFundo: cores.acentoSuave,
    corIcone: cores.destaque,
  },
  {
    id: 'caixa',
    rotulo: 'Financeiro',
    descricao: 'Turnos, sangrias, reforços e despesas',
    icone: 'financeiro',
    corFundo: cores.sucessoSuave,
    corIcone: cores.sucesso,
  },
  {
    id: 'produtos',
    rotulo: 'Produtos',
    descricao: 'Ranking do que mais vende e fatia (%)',
    icone: 'produtos',
    corFundo: cores.acentoSuave,
    corIcone: cores.destaque,
  },
  {
    id: 'desempenho',
    rotulo: 'Desempenho',
    descricao: 'Campeões, previsão da semana e do mês',
    icone: 'desempenho',
    corFundo: cores.sucessoSuave,
    corIcone: cores.sucesso,
  },
  {
    id: 'horarios',
    rotulo: 'Horários',
    descricao: 'Quando a loja enche · pico por hora',
    icone: 'horarios',
    corFundo: cores.azulFundo,
    corIcone: cores.azul,
  },
];

export function MaisTela({ metricas, email, aoAbrirFerramenta, aoAbrirHorarios, aoSair }: Props) {
  const pronto = metricas.nome === 'pronto' ? metricas : null;
  const semana = pronto?.semana ?? null;

  return (
    <ScrollView contentContainerStyle={estilos.rolagem}>
      <TituloDaTela titulo="Menu" apoio="Ferramentas da loja e conta" />
      {metricas.nome === 'carregando' ? <Carregando /> : null}
      {metricas.nome === 'erro' ? <ErroDeLeitura titulo="Não deu para ler o resumo" mensagem={metricas.mensagem} /> : null}

      <Secao titulo="Ferramentas">
        <CartaoBranco semRecheio>
          {ATALHOS_DO_MENU.map((item, i) => (
            <LinhaDaLista
              key={item.id}
              ultima={i === ATALHOS_DO_MENU.length - 1}
              aoTocar={() => aoAbrirFerramenta(item.id)}
              rotulo={item.rotulo}
            >
              <View style={estilos.linha}>
                <Medalhao tamanho={40} corFundo={item.corFundo}>
                  <Icone nome={item.icone} cor={item.corIcone} tamanho={20} />
                </Medalhao>
                <View style={estilos.meio}>
                  <Text style={textos.nome}>{item.rotulo}</Text>
                  <Text style={textos.fraquissimo}>{item.descricao}</Text>
                </View>
                <Icone nome="seta" cor={cores.textoFraquissimo} tamanho={18} />
              </View>
            </LinhaDaLista>
          ))}
        </CartaoBranco>
      </Secao>


      <Secao titulo="Horários · quando a loja enche" aoVerMais={aoAbrirHorarios}>
        <CartaoBranco>
          {semana && semana.horarios.length > 0 ? (
            <BarrasDasHoras horas={semana.horarios} />
          ) : (
            <Text style={textos.fraco}>As horas aparecem quando houver vendas espelhadas nesta semana.</Text>
          )}
        </CartaoBranco>
      </Secao>

      <Secao titulo="Conta">
        <CartaoBranco semRecheio>
          <LinhaDaLista>
            <View style={estilos.linha}>
              <Medalhao tamanho={36} corFundo={cores.superficie2}>
                <Icone nome="email" cor={cores.textoFraco} tamanho={18} />
              </Medalhao>
              <Text style={[textos.nome, estilos.meio]} numberOfLines={1}>
                {email}
              </Text>
            </View>
          </LinhaDaLista>
          <Toque accessibilityRole="button" accessibilityLabel="Sair desta conta" onPress={aoSair} style={estilos.sair}>
            <Medalhao tamanho={36} corFundo={cores.perigoSuave}>
              <Icone nome="sair" cor={cores.perigo} tamanho={18} />
            </Medalhao>
            <Text style={estilos.sairTexto}>Sair desta conta</Text>
          </Toque>
        </CartaoBranco>
      </Secao>
    </ScrollView>
  );
}

const ALTURA_DAS_BARRAS = 104;

/** As barras por hora com o pico em laranja da marca. Altura e classe vêm prontas do PDV. */
export function BarrasDasHoras({ horas }: { horas: HoraDoMovimento[] }) {
  const pico = horas.find((h) => h.classe === 'PICO') ?? null;
  return (
    <View style={estilos.barrasBloco}>
      <View style={estilos.barras}>
        {horas.map((h) => (
          <View key={h.hora} style={estilos.coluna} accessible accessibilityLabel={`${horaEmTexto(h.hora)}: ${h.vendas} vendas`}>
            <View style={estilos.colunaTrilho}>
              <View
                style={[
                  estilos.barra,
                  {
                    height: Math.max(8, (h.barraFaturamento / 100) * ALTURA_DAS_BARRAS),
                    backgroundColor:
                      h.classe === 'PICO' ? cores.acento : h.classe === 'SEM_VENDA' ? cores.trilho : cores.azulSuave,
                  },
                ]}
              />
            </View>
            <Text style={estilos.hora}>{horaEmTexto(h.hora)}</Text>
          </View>
        ))}
      </View>
      {pico ? (
        <Text style={textos.fraco}>
          Pico às <Text style={estilos.forte}>{horaEmTexto(pico.hora)}</Text> · prepare a equipe
        </Text>
      ) : null}
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { paddingHorizontal: 18, paddingTop: 14, paddingBottom: 32, gap: 20 },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  meio: { flex: 1, gap: 2 },
  sair: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingHorizontal: 16, minHeight: 56 },
  sairTexto: { color: cores.perigo, fontSize: 15, fontWeight: '700' },

  barrasBloco: { gap: 12 },
  barras: { flexDirection: 'row', alignItems: 'flex-end', gap: 6 },
  coluna: { flex: 1, alignItems: 'center', gap: 6 },
  colunaTrilho: { height: ALTURA_DAS_BARRAS, width: '100%', justifyContent: 'flex-end' },
  barra: { width: '100%', borderRadius: 8 },
  hora: { color: cores.textoFraco, fontSize: 10, fontWeight: '600' },
  forte: { color: cores.texto, fontWeight: '700' },
});
