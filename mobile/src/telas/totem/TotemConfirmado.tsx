import { Pressable, StyleSheet, Text, View } from 'react-native';

import { PedidoTotemAceito } from '../../contrato';
import { formatarReais } from '../../totem/formato';
import { TipoConsumoTotem, temaTotem } from '../../totem/tema';

type Props = {
  nomeCliente: string;
  tipoConsumo: TipoConsumoTotem;
  aceito: PedidoTotemAceito;
  aoNovoPedido: () => void;
  aoPedirSaida: () => void;
};

export function TotemConfirmado({
  nomeCliente,
  tipoConsumo,
  aceito,
  aoNovoPedido,
  aoPedirSaida,
}: Props) {
  const rotuloConsumo = tipoConsumo === 'LOCAL' ? 'Consumir no local' : 'Para levar';

  return (
    <View style={estilos.tela}>
      <Pressable
        accessibilityLabel="Área administrativa"
        delayLongPress={5000}
        onLongPress={aoPedirSaida}
        style={estilos.cantoSecreto}
      />

      <View style={estilos.cartao}>
        <View style={estilos.seloConfirmado}>
          <Text style={estilos.saudacao}>
            Obrigado, {nomeCliente}! · {rotuloConsumo}
          </Text>
        </View>

        <Text style={estilos.rotulo}>SEU NÚMERO</Text>
        <View style={estilos.caixaNumero}>
          <Text style={estilos.numero}>{aceito.numero}</Text>
        </View>
        <Text style={estilos.instrucao}>Pague no caixa dizendo este número</Text>
        <Text style={estilos.total}>{`Total: ${formatarReais(aceito.total)}`}</Text>

        {!aceito.impressao.sucesso ? (
          <View style={estilos.avisoAmbar}>
            <Text style={estilos.textoAmbar}>
              Pedido registrado! A via impressa não saiu — informe o número {aceito.numero} no caixa.
            </Text>
          </View>
        ) : null}

        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Novo pedido"
          onPress={aoNovoPedido}
          style={estilos.botao}
        >
          <Text style={estilos.textoBotao}>Fazer novo pedido</Text>
        </Pressable>
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  tela: {
    flex: 1,
    backgroundColor: temaTotem.fundo,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 32,
  },
  cantoSecreto: { position: 'absolute', top: 0, left: 0, width: 96, height: 96 },
  cartao: {
    width: '100%',
    maxWidth: 700,
    backgroundColor: temaTotem.superficie,
    borderRadius: 28,
    padding: 36,
    alignItems: 'center',
    gap: 16,
    borderWidth: 1,
    borderColor: temaTotem.borda,
    shadowColor: '#000',
    shadowOpacity: 0.06,
    shadowRadius: 20,
    shadowOffset: { width: 0, height: 8 },
    elevation: 4,
  },
  seloConfirmado: {
    backgroundColor: temaTotem.verdeSuave,
    paddingHorizontal: 20,
    paddingVertical: 8,
    borderRadius: 999,
  },
  saudacao: { color: temaTotem.verde, fontSize: 19, fontWeight: '800', textAlign: 'center' },
  rotulo: { color: temaTotem.textoFraco, fontSize: 20, fontWeight: '800', letterSpacing: 2 },
  caixaNumero: {
    backgroundColor: temaTotem.laranjaSuave,
    borderColor: temaTotem.laranja,
    borderWidth: 2,
    borderRadius: 24,
    paddingHorizontal: 40,
    paddingVertical: 12,
  },
  numero: { color: temaTotem.laranjaEscuro, fontSize: 88, fontWeight: '900' },
  instrucao: { color: temaTotem.texto, fontSize: 32, fontWeight: '900' },
  total: { color: temaTotem.textoSecundario, fontSize: 24, fontWeight: '800' },
  avisoAmbar: {
    backgroundColor: temaTotem.ambarFundo,
    borderColor: temaTotem.ambarBorda,
    borderWidth: 1.5,
    borderRadius: 14,
    padding: 16,
    maxWidth: 600,
  },
  textoAmbar: { color: temaTotem.ambarTexto, fontSize: 17, fontWeight: '700', textAlign: 'center' },
  botao: {
    marginTop: 8,
    minHeight: 68,
    minWidth: 320,
    paddingHorizontal: 32,
    borderRadius: 16,
    backgroundColor: temaTotem.laranja,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: temaTotem.laranjaEscuro,
    shadowOpacity: 0.22,
    shadowRadius: 8,
    shadowOffset: { width: 0, height: 3 },
    elevation: 4,
  },
  textoBotao: { color: '#FFFFFF', fontSize: 22, fontWeight: '900' },
});
