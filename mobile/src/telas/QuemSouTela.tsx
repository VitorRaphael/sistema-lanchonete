/**
 * "Quem está atendendo?" — o garçom toca no próprio nome (B2.2).
 *
 * Existe porque o pedido do celular saía sem `funcionario_id`: a comanda ficava
 * sem quem atendeu, no cupom e no recibo. Aparece logo depois de parear como
 * atendente (o totem e o dono não passam aqui), na abertura do aparelho que
 * pareou antes desta versão e ainda não escolheu, pelo "trocar" do Salão e
 * quando o Núcleo recusa um pedido porque quem atendia foi desativado ou
 * excluído no PDV — aí com a mensagem dele, e o pedido continua anotado.
 *
 * A lista é a de `GET /funcionarios` — a mesma do consumo interno —, relida a
 * cada vez que a tela abre: quem foi desativado no PDV some daqui. A ordem é
 * desta tela: o cargo `Garçom` primeiro (é quem tira pedido), depois os demais
 * ativos (gerente e caixa também atendem no food truck), por nome dentro de
 * cada grupo. Não existe cargo "Atendente" no PDV.
 *
 * A escolha é do `App.tsx`, que a guarda no aparelho; esta tela só lista e
 * devolve quem foi tocado.
 */

import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from 'react-native';

import { FuncionarioDoConsumo } from '../contrato';
import { Conexao, FalhaDoNucleo, funcionariosDoConsumo } from '../nucleo';
import { AtendenteEscolhido } from '../pareamento';
import { Botao, Cartao, Toque } from '../ui';
import { IconeCheck, visual } from './visualAtendente';

/** O texto de `CargoFuncionario.GARCOM` no PDV (`domain/enums.py`). */
const CARGO_DO_GARCOM = 'Garçom';

type Props = {
  conexao: Conexao;
  loja: string;
  /** Quem já está escolhido (veio do "trocar"), para aparecer marcado. */
  atual: AtendenteEscolhido | null;
  /** A mensagem do Núcleo quando a tela abriu por recusa de quem atendia. */
  aviso?: string | null;
  /** Há um pedido anotado esperando a escolha para ser enviado. */
  pedidoEsperando?: boolean;
  aoEscolher: (atendente: AtendenteEscolhido) => void;
  aoFalhar: (falha: FalhaDoNucleo) => void;
};

/** Garçons primeiro, depois os demais; por nome (pt-BR) dentro de cada grupo. */
export function ordenarQuemAtende(lista: FuncionarioDoConsumo[]): FuncionarioDoConsumo[] {
  const porNome = (a: FuncionarioDoConsumo, b: FuncionarioDoConsumo) =>
    a.nome.localeCompare(b.nome, 'pt-BR');
  const garcons = lista.filter((f) => f.cargo === CARGO_DO_GARCOM).sort(porNome);
  const demais = lista.filter((f) => f.cargo !== CARGO_DO_GARCOM).sort(porNome);
  return [...garcons, ...demais];
}

export function QuemSouTela({
  conexao,
  loja,
  atual,
  aviso = null,
  pedidoEsperando = false,
  aoEscolher,
  aoFalhar,
}: Props) {
  const [equipe, setEquipe] = useState<FuncionarioDoConsumo[] | null>(null);
  // Nasce `true`: a primeira leitura começa junto com a tela (ver `SalaoTela`).
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);

  /** A leitura em si. Todo `setState` daqui acontece DEPOIS do `await`. */
  const buscar = useCallback(async () => {
    try {
      const resposta = await funcionariosDoConsumo(conexao);
      setEquipe(ordenarQuemAtende(resposta.funcionarios));
      setErro(null);
    } catch (falha) {
      if (falha instanceof FalhaDoNucleo) {
        // Token caído é fim do pareamento: quem trata é o App.
        if (falha.codigo === 'TOKEN' || falha.codigo === 'APP_VELHO') {
          aoFalhar(falha);
          return;
        }
        setErro(falha.message);
      } else {
        setErro('Não foi possível ler a equipe do caixa.');
      }
    } finally {
      setCarregando(false);
    }
  }, [conexao, aoFalhar]);

  useEffect(() => {
    void (async () => {
      await buscar();
    })();
  }, [buscar]);

  const tentarDeNovo = () => {
    setCarregando(true);
    void buscar();
  };

  const vazia = equipe !== null && equipe.length === 0;

  return (
    <View style={estilos.tela}>
      <View style={estilos.cabecalho}>
        <Text style={estilos.marca} numberOfLines={1}>
          {loja.toUpperCase()}
        </Text>
        <Text accessibilityRole="header" style={estilos.titulo}>
          Quem está atendendo?
        </Text>
        <Text style={estilos.ajuda}>Toque no seu nome. Os pedidos deste celular saem com ele.</Text>
      </View>

      {aviso ? (
        <Cartao tom="perigo" style={estilos.cartao}>
          <Text style={estilos.erro}>{aviso}</Text>
          {pedidoEsperando ? (
            <Text style={estilos.ajuda}>
              O pedido não foi enviado e continua anotado. Escolha quem está atendendo para enviá-lo.
            </Text>
          ) : null}
        </Cartao>
      ) : null}

      {erro ? (
        <Cartao tom="perigo" style={estilos.cartao}>
          <Text style={estilos.erro}>{erro}</Text>
        </Cartao>
      ) : null}

      {vazia ? (
        <Text style={estilos.vazio}>
          Nenhum funcionário ativo no caixa. Cadastre a equipe em Funcionários, no PDV, e toque em
          &quot;Tentar de novo&quot;.
        </Text>
      ) : null}

      {erro || vazia ? (
        <Botao
          rotulo="Tentar de novo"
          variante="secundario"
          ocupado={carregando}
          aoTocar={tentarDeNovo}
          style={estilos.tentar}
        />
      ) : null}

      {equipe === null && carregando ? (
        <View style={estilos.centro}>
          <ActivityIndicator color={visual.acento} size="large" />
        </View>
      ) : (
        <FlatList
          data={equipe ?? []}
          keyExtractor={(f) => String(f.id)}
          contentContainerStyle={estilos.lista}
          renderItem={({ item }) => (
            <Pessoa
              funcionario={item}
              escolhida={atual?.id === item.id}
              aoTocar={() => aoEscolher({ id: item.id, nome: item.nome })}
            />
          )}
        />
      )}
    </View>
  );
}

function Pessoa({
  funcionario,
  escolhida,
  aoTocar,
}: {
  funcionario: FuncionarioDoConsumo;
  escolhida: boolean;
  aoTocar: () => void;
}) {
  return (
    <Toque
      accessibilityRole="button"
      accessibilityLabel={
        funcionario.cargo ? `${funcionario.nome}, ${funcionario.cargo}` : funcionario.nome
      }
      accessibilityState={{ selected: escolhida }}
      onPress={aoTocar}
      style={[estilos.pessoa, escolhida && estilos.pessoaEscolhida]}
    >
      <View style={estilos.inicial}>
        <Text style={estilos.inicialTexto}>{funcionario.nome.charAt(0).toUpperCase()}</Text>
      </View>
      <View style={estilos.pessoaTexto}>
        <Text style={estilos.nome} numberOfLines={1}>
          {funcionario.nome}
        </Text>
        {funcionario.cargo ? <Text style={estilos.cargo}>{funcionario.cargo}</Text> : null}
      </View>
      {escolhida ? <IconeCheck cor={visual.acento} tamanho={22} /> : null}
    </Toque>
  );
}

const estilos = StyleSheet.create({
  tela: { flex: 1, backgroundColor: visual.fundo },
  centro: { flex: 1, justifyContent: 'center', alignItems: 'center' },
  cabecalho: { paddingTop: 16, paddingHorizontal: 18, paddingBottom: 12, gap: 4 },
  marca: { color: visual.acento, fontSize: 11, fontWeight: '800', letterSpacing: 0.9 },
  titulo: { color: visual.texto, fontSize: 24, fontWeight: '800', lineHeight: 30 },
  ajuda: { color: visual.textoFraco, fontSize: 15, lineHeight: 21 },
  cartao: { marginHorizontal: 16, marginBottom: 8, gap: 4 },
  erro: { color: visual.ocupada, fontSize: 15, lineHeight: 21 },
  vazio: { color: visual.textoFraco, paddingHorizontal: 18, paddingVertical: 8, lineHeight: 21 },
  tentar: { marginHorizontal: 16, marginBottom: 8 },
  lista: { paddingHorizontal: 16, paddingBottom: 28, gap: 8 },
  pessoa: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 64,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: visual.raio,
    backgroundColor: visual.cartao,
    borderWidth: 1.5,
    borderColor: visual.borda,
  },
  pessoaEscolhida: { backgroundColor: visual.cartaoNoPedido, borderColor: visual.acento },
  inicial: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: visual.controle,
  },
  inicialTexto: { color: visual.acentoDestaque, fontSize: 17, fontWeight: '800' },
  pessoaTexto: { flex: 1, gap: 2 },
  nome: { color: visual.texto, fontSize: 17, fontWeight: '700' },
  cargo: { color: visual.textoFraco, fontSize: 13, fontWeight: '500' },
});
