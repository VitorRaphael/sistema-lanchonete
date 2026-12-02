# Fases de entrega

> Regra (D00): uma fase só começa depois que a anterior roda **na loja** sem
> incidentes pelo prazo do seu portão. Entregar menos, funcionando 100%, vale
> mais que entregar tudo com bugs.

## Fase 0 — Fundação (sem a cliente)
- Repositório próprio a partir do Sistema PDV e base nova de migrações.
- Remoção de mesas, salão, app do atendente, comanda aberta e tudo o que for
  específico de outra loja.
- Tema e marca configuráveis (a V1 usa um tema neutro).
- Suíte de testes verde, guarda de integridade e testes no CI.
- **Portão:** suíte verde e o caixa medido na máquina-alvo (memória e tempo de
  abertura).

## Marco — Demo para a dona
- Fase 0 concluída: sem mesas, sem garçom, sem a marca de outra loja, tema neutro.
- Já no fluxo novo: totem → fila em cartões no caixa → receber → comanda e senha →
  marcar como entregue, com um cardápio fictício de lanchonete num banco de demo.
- Roda no notebook (caixa) e num tablet (totem).

## Fase 1 — Operação (o MVP que vai para a loja)
- Totem: cardápio, nome, número em destaque, inatividade (30 s + 10 s), "fechado".
- Caixa: fila em cartões, balcão, pagamento nas 4 formas, `PRONTO`/`PREPARO_LOCAL`.
- Impressão da comanda de preparo e da via com senha; fila de contingência.
- Marcar como entregue, Desfazer e Entregues recentes.
- Cancelamento com motivo (antes e depois do pagamento).
- Caixa completo com conferência cega de dinheiro e maquininha; resumo do dia
  por forma de pagamento.
- Pausa manual de item no caixa.
- Autocuidado: backup diário, rotação de logs, diagnóstico, verificação de
  disco e de relógio, início junto com o Windows.
- **Manual embutido** (Ajuda em cada tela) e manual impresso.
- **Portão:** 3 semanas na loja sem incidente que exija suporte.

## Fase 2 — Estoque
- Livro-razão, baixa e estorno, reserva, estoque mínimo e saída automática do ar.
- Entradas, perdas com motivo e ajustes.
- Conferência cega diária no fechamento; divergências visíveis no caixa.
- **Portão:** 3 semanas com conferências fechando, sem divergência inexplicada.

## Fase 3 — Nuvem e App da Dona
- Espelho: métricas, estado do cardápio e do estoque, avisos, saúde do caixa,
  limpeza de 90 dias e controle de cota.
- Comandos: pausar, reativar, entrada e ajuste de estoque, com validade.
- App: cardápio, estoque, avisos por prioridade e números enxutos.
- **Portão:** 4 semanas com o consumo medido abaixo de 15% das cotas.

## Fase 4 — Evoluções (só com novo acordo com a cliente)
- Painel de senhas numa TV (o estado `PRONTO` já existe).
- Ficha técnica de insumos.
- Consumo de funcionário, se a dona quiser.
- Combo de estudante com preço próprio.
- Pagamento no totem.
- Identidade visual da loja.

## Encerramento da implantação
- Período de **operação assistida** combinado com a dona (os portões das fases).
- Entrega do manual, do roteiro de reinstalação e das contas e senhas da nuvem
  **em nome da dona**.
- A partir daí, melhorias e novos pedidos são um serviço à parte.
