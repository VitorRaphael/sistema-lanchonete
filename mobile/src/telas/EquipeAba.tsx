/**
 * Funcionários → Funcionários (2026-11-01): a equipe ativa, com cadastro, edição e
 * demissão pelo celular. O app só PEDE; o PDV aplica (`nuvem/pedidos.py`).
 *
 * Demitir é desligar: a pessoa sai desta lista e das métricas futuras, mas o PDV
 * guarda tudo o que ela vendeu e consumiu. Demitir pede a senha do app.
 */

import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import {
  CARGOS,
  FuncionarioDaEquipe,
  PedidoDeFuncionario,
  pedidoDeCadastro,
  pedidoDeDemissao,
} from '../dono/equipe';
import { cores } from '../dono/tema';
import { Botao, Campo, Rotulo } from '../ui';
import { EnviarPedidoTela } from './EnviarPedidoTela';
import { Avatar, CartaoBranco, Filtro, LinhaDaLista, Vazio, textos } from './PecasDoDono';
import type { CanalDaQuitacao } from './QuitarTela';

type Props = {
  equipe: FuncionarioDaEquipe[] | null;
  uid: string;
  email: string;
  canal: CanalDaQuitacao | null;
  aoAtualizar: () => void;
};

type Tela =
  | { nome: 'lista' }
  | { nome: 'formulario'; editando: FuncionarioDaEquipe | null }
  | { nome: 'confirmar-demissao'; f: FuncionarioDaEquipe }
  | { nome: 'enviar'; titulo: string; pedido: PedidoDeFuncionario; comSenha: boolean };

export function EquipeAba({ equipe, uid, email, canal, aoAtualizar }: Props) {
  const [tela, setTela] = useState<Tela>({ nome: 'lista' });

  if (tela.nome === 'enviar' && canal !== null) {
    return (
      <EnviarPedidoTela
        titulo={tela.titulo}
        pedido={tela.pedido}
        uid={uid}
        canal={canal}
        comSenha={tela.comSenha}
        aoFechar={(mudou) => {
          setTela({ nome: 'lista' });
          if (mudou) aoAtualizar();
        }}
      />
    );
  }

  if (tela.nome === 'formulario') {
    return (
      <Formulario
        editando={tela.editando}
        email={email}
        aoCancelar={() => setTela({ nome: 'lista' })}
        aoDemitir={tela.editando ? () => setTela({ nome: 'confirmar-demissao', f: tela.editando! }) : null}
        aoEnviar={(pedido, titulo) => setTela({ nome: 'enviar', titulo, pedido, comSenha: false })}
      />
    );
  }

  if (tela.nome === 'confirmar-demissao') {
    return (
      <View style={estilos.confirmar}>
        <Text style={estilos.titulo}>Demitir {tela.f.nome}?</Text>
        <Text style={textos.fraco}>
          {tela.f.nome} sai da lista e das métricas daqui para frente. Tudo o que vendeu e consumiu até hoje continua guardado,
          para os seus gráficos não perderem o passado.
        </Text>
        <Botao
          rotulo="Demitir (pede a senha)"
          aoTocar={() => setTela({ nome: 'enviar', titulo: 'Demissão', pedido: pedidoDeDemissao(tela.f.id, email), comSenha: true })}
        />
        <Botao rotulo="Voltar" variante="link" aoTocar={() => setTela({ nome: 'formulario', editando: tela.f })} />
      </View>
    );
  }

  const ativos = (equipe ?? []).filter((f) => f.ativo);
  return (
    <>
      {canal !== null ? <Botao rotulo="+ Novo funcionário" aoTocar={() => setTela({ nome: 'formulario', editando: null })} /> : null}
      {equipe === null ? (
        <Vazio titulo="Equipe ainda não publicada" texto="O PDV publica a lista de funcionários em alguns minutos depois de ligar com internet." />
      ) : ativos.length === 0 ? (
        <Vazio titulo="Nenhum funcionário ativo" texto="Cadastre o primeiro pelo botão acima." />
      ) : (
        <CartaoBranco semRecheio>
          {ativos.map((f, i) => (
            <LinhaDaLista
              key={f.id}
              ultima={i === ativos.length - 1}
              rotulo={`${f.nome}, ${f.cargo ?? 'sem cargo'}`}
              aoTocar={canal !== null ? () => setTela({ nome: 'formulario', editando: f }) : undefined}
            >
              <View style={estilos.linha}>
                <Avatar nome={f.nome} tamanho={44} />
                <View style={estilos.flex}>
                  <Text style={textos.nome}>{f.nome}</Text>
                  <Text style={textos.fraquissimo}>{[f.cargo, f.turnoHorario].filter(Boolean).join(' · ') || 'Sem cargo definido'}</Text>
                </View>
              </View>
            </LinhaDaLista>
          ))}
        </CartaoBranco>
      )}
    </>
  );
}

function Formulario({
  editando,
  email,
  aoCancelar,
  aoDemitir,
  aoEnviar,
}: {
  editando: FuncionarioDaEquipe | null;
  email: string;
  aoCancelar: () => void;
  aoDemitir: (() => void) | null;
  aoEnviar: (pedido: PedidoDeFuncionario, titulo: string) => void;
}) {
  const [nome, setNome] = useState(editando?.nome ?? '');
  const [cargo, setCargo] = useState<string | null>(editando?.cargo ?? null);
  const [telefone, setTelefone] = useState(editando?.telefone ?? '');
  const [turno, setTurno] = useState(editando?.turnoHorario ?? '');
  const [erro, setErro] = useState<string | null>(null);

  const salvar = () => {
    const m = pedidoDeCadastro({ nome, cargo, telefone, turno }, email, editando?.id ?? null);
    if (!m.ok) return setErro(m.mensagem);
    aoEnviar(m.pedido, editando ? 'Cadastro atualizado' : 'Funcionário cadastrado');
  };

  return (
    <View style={estilos.form}>
      <Text style={estilos.titulo}>{editando ? 'Editar funcionário' : 'Novo funcionário'}</Text>
      <Rotulo>Nome</Rotulo>
      <Campo value={nome} onChangeText={setNome} placeholder="Nome completo" autoCapitalize="words" maxLength={120} />
      <Rotulo>Cargo</Rotulo>
      <View style={estilos.cargos}>
        {CARGOS.map((c) => (
          <Filtro key={c} rotulo={c} ativo={cargo === c} aoTocar={() => setCargo(cargo === c ? null : c)} />
        ))}
      </View>
      <Rotulo>Telefone (opcional)</Rotulo>
      <Campo value={telefone} onChangeText={setTelefone} placeholder="(00) 00000-0000" keyboardType="phone-pad" maxLength={30} />
      <Rotulo>Turno / horário (opcional)</Rotulo>
      <Campo value={turno} onChangeText={setTurno} placeholder="Ex.: Noite · 18h–00h" maxLength={60} />
      {erro !== null ? <Text style={estilos.erro}>{erro}</Text> : null}
      <Botao rotulo={editando ? 'Salvar alterações' : 'Cadastrar'} aoTocar={salvar} />
      {aoDemitir !== null ? <Botao rotulo="Demitir" variante="secundario" aoTocar={aoDemitir} /> : null}
      <Botao rotulo="Cancelar" variante="link" aoTocar={aoCancelar} />
    </View>
  );
}

const estilos = StyleSheet.create({
  flex: { flex: 1 },
  linha: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  form: { gap: 10 },
  confirmar: { gap: 14 },
  titulo: { color: cores.texto, fontSize: 22, fontWeight: '800' },
  cargos: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  erro: { color: cores.perigo, fontSize: 14 },
});
