"""O servidor HTTP da rede local — V2 Fase 1 do Projeto Turing.

Fala com o app do atendente (`mobile/`, Fase 2) pelo Wi-Fi do food truck, e com
mais ninguém: sem nuvem no meio, sem TLS (rede fechada) e sem descoberta
automática — o endereço chega pelo QR da tela de pareamento. O contrato inteiro,
rota por rota, está em `docs/mobile/contrato-da-api.md`, e é ele a verdade;
este pacote é a implementação dele.

**Nada aqui importa Qt, e isto é uma cerca, não um acaso.** O servidor roda numa
thread própria (`api/servidor.py`) enquanto o PDV está aberto, e tocar num
widget de fora da thread do Qt é o jeito clássico de fazer um app gráfico morrer
sem log. O caminho de volta — avisar as telas de que chegou pedido do celular —
é problema da Fase 2, e vai ser resolvido com sinal do Qt, do lado de lá da
cerca.

A outra cerca é a `Session`: cada requisição monta o seu próprio `UnitOfWork`
(ver `api/contexto.py`), porque a `Session` do PDV é única, vive o processo
inteiro e pertence à thread do Qt — `Session` do SQLAlchemy não é thread-safe.
O que faz duas conexões escreverem no mesmo SQLite sem se atropelarem é o par
`journal_mode=WAL` + `busy_timeout` que já está em `repository/base.py`, posto
lá em 2026-09-06 pensando exatamente neste dia.
"""
