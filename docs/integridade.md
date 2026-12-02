# Guarda de integridade

Este repositório é público e documenta um trabalho feito para uma cliente real.
A guarda impede que entrem no histórico:

- dados da cliente e da loja (nome, identificadores de máquina, fotos);
- bancos de dados, backups e credenciais;
- configurações pessoais e de IA, e as notas pessoais do cofre Obsidian.

## Como funciona

- `tools/integridade/verificar.py`: usa só a biblioteca padrão do Python. Confere
  caminhos proibidos, padrões de segredo e dados pessoais, e uma lista de padrões
  privados que fica **fora** do repositório (`~/.config/integridade/padroes-privados.txt`).
- `.githooks/`: rodam a verificação no `pre-commit`, no `commit-msg` e no `pre-push`
  (ativados com `git config core.hooksPath .githooks`).
- `.github/workflows/integridade.yml`: a cada push, confere os arquivos atuais e o
  histórico inteiro.

Falso positivo: escrever `integridade: permitir` na mesma linha, só quando o valor
for comprovadamente fictício.
