# Sistema Lanchonete

[![Integridade](https://github.com/VitorRaphael/sistema-lanchonete/actions/workflows/integridade.yml/badge.svg?branch=main)](docs/integridade.md)
![Situação](https://img.shields.io/badge/situa%C3%A7%C3%A3o-escopo%20e%20arquitetura-blue)
![Licença](https://img.shields.io/badge/licen%C3%A7a-propriet%C3%A1ria-lightgrey)

Sistema de autoatendimento e ponto de venda para uma **lanchonete de faculdade**:
totens na rede local, caixa com fila de pedidos em cartões, estoque com
conferência cega e um app enxuto para a dona acompanhar e agir de longe.

> 🇺🇸 **In English:** a self-service kiosk and point-of-sale system for a small
> college snack bar. Three tablets take orders over the local network, a single
> offline-first desktop register (Python/PySide6, SQLite) takes payment, prints
> kitchen tickets and pickup numbers, and controls stock with blind counts; the
> owner's mobile app (React Native) reads daily aggregates from a free-tier cloud
> mirror and sends idempotent remote commands. Built on the architecture of my
> [Sistema PDV](https://github.com/VitorRaphael/sistema-pdv). Proprietary code,
> public for evaluation only.

> **Código proprietário: todos os direitos reservados.** O repositório é
> público só para leitura e avaliação. Não é open source; veja [`LICENSE`](LICENSE).

## O problema

Hoje tudo é manual. A funcionária anota nome, pedido, total e forma de
pagamento num caderno. O que está pronto (salgado do expositor, bebida, doce) é
entregue na hora; o que é feito na chapa é chamado no grito, sem senha. Não há
controle de estoque confiável nem conferência contra desvios. A emissão fiscal
continua num sistema externo, onde a dona lança o **total do dia**.

## O que o sistema faz

| Parte | O que faz |
|---|---|
| **Totem** (3 tablets, rede local) | O cliente monta o pedido, informa o nome e recebe um número. O pedido nasce **aguardando pagamento** na fila do caixa. Item pausado ou esgotado some do cardápio em segundos. |
| **Caixa** (desktop, offline) | Fila de pedidos em cartões. Ao receber: item pronto é entregue na hora; se há item de preparo, imprime a comanda e a senha, e o cartão fica "em preparo" até ser marcado como entregue. Caixa completo (abertura, sangria, reforço, despesa, fechamento cego) e resumo diário por forma de pagamento para o lançamento fiscal. |
| **Estoque** (no caixa) | Baixa no pagamento, reserva enquanto o pedido espera, saída automática do ar ao atingir o mínimo, entradas, perdas com motivo e conferência cega diária. |
| **App da Dona** (celular, nuvem) | Pausar e reativar itens, dar entrada de estoque, receber alertas (divergências, faltas de caixa, cancelamentos) e ver métricas enxutas. Nunca altera o banco: envia comandos que o caixa valida. |

## Princípios de engenharia

- **Um produto para durar.** Instalado, ele precisa funcionar de 3 a 4 anos sem
  visita técnica: se mantém sozinho, avisa quando algo sai do normal e traz o
  manual dentro. Entre mais funções e menos falhas, ficam menos falhas.
- **O caixa nunca depende da internet.** O SQLite local é a única fonte da verdade.
- **Dinheiro em `Decimal`** no caixa e em texto fora dele; o app só exibe.
- **Comandos remotos idempotentes**, com validade e resposta `APLICADO`/`RECUSADO`.
- **Custo zero de nuvem por anos**, com orçamento explícito de leituras, escritas e armazenamento.
- **Leve para uma máquina de 2013** (dual-core, 4 GB de RAM) que já existe na loja.
- **Falha de impressora nunca derruba venda.**

## Documentação

| Documento | Conteúdo |
|---|---|
| [`docs/escopo.md`](docs/escopo.md) | Escopo funcional da V1, fluxos e o que fica de fora |
| [`docs/arquitetura.md`](docs/arquitetura.md) | Componentes, máquina de estados do pedido, estoque e concorrência |
| [`docs/decisoes.md`](docs/decisoes.md) | Registro das decisões e do porquê de cada uma |
| [`docs/nuvem-orcamento.md`](docs/nuvem-orcamento.md) | Conta de consumo da nuvem gratuita para ~400 vendas/dia |
| [`docs/fases.md`](docs/fases.md) | Fases de entrega, do MVP às evoluções |
| [`docs/integridade.md`](docs/integridade.md) | Guarda que impede dados da cliente e segredos no repositório |

## Situação

**Escopo e arquitetura** (dezembro de 2026). A próxima etapa é apresentar a
proposta à dona com uma demonstração, e então começar a Fase 0.

## Autor

Vitor Raphael Gil
