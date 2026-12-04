# Configurar o Firebase da lanchonete

O caixa funciona sem internet; a nuvem só serve ao app da dona (D11). O projeto
é **exclusivo da loja**: nunca o de outro cliente. A ferramenta de teste recusa
o projeto do Sistema PDV pelo id.

Há dois projetos, com os mesmos passos:

| Projeto | Para quê | Pasta de dados do caixa |
|---|---|---|
| `sistema-lanchonete-teste` | apresentação e testes, com a base de demonstração | `~/.sistema_lanchonete_teste/` |
| o da loja (a criar na instalação) | a loja de verdade | a do caixa instalado |

## 1. Projeto e Firestore

1. <https://console.firebase.google.com> → **Adicionar projeto**. Google
   Analytics **desligado**.
2. **Firestore Database** → Criar banco de dados → **Edição Standard** → local
   `southamerica-east1` (não muda depois) → modo de produção.
3. **Firestore → Regras:** colar o arquivo inteiro
   [`firestore.rules`](firestore.rules) e **Publicar**.

## 2. A chave do caixa (service account)

**Configurações do projeto → Contas de serviço → Gerar nova chave privada.** O
arquivo vai para `<pasta de dados>/nuvem/credencial.json` e **nunca** entra no
repositório, no `.exe` ou numa conversa: ele dá escrita no banco. Ao lado dele,
`<pasta de dados>/nuvem/nuvem.json`:

```json
{
  "projeto_id": "<id do projeto>",
  "restaurante_id": "lanchonete-teste",
  "credencial": "credencial.json"
}
```

## 3. O app da dona

1. **Authentication** → E-mail/senha ativado. **Users → Adicionar usuário**
   (e-mail e senha da dona). Não há cadastro dentro do app, de propósito.
   Anote o **UID**.
2. **Configurações do projeto → Geral → Seus apps → Web (`</>`)**, sem Hosting.
   Os quatro campos `apiKey`, `authDomain`, `projectId` e `appId` vão para
   `mobile/.env` (modelo em `mobile/.env.example`). Não são segredo: quem
   protege os dados são as regras e a conta.
3. O vínculo `donos/{UID} → restaurante_id` diz qual loja a conta lê. Na base de
   teste ele é criado pela ferramenta (abaixo).

## 4. Subir a base de teste

```bash
.venv/bin/python tools/ambiente_de_teste.py --publicar --vincular-dona <UID>
```

Usa o mesmo espelho do caixa (`nuvem/worker.py`): agregados por dia, semana e
mês, as últimas vendas, turnos e avisos.
