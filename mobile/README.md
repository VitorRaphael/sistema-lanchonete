# App do Sistema Lanchonete — totem e app da dona

Veio do app do Sistema PDV, sem o papel do garçom. Um aplicativo, dois papéis,
escolhidos na primeira abertura:

| Papel | Com quem fala | Precisa de |
|---|---|---|
| **Totem** (tablet do balcão) | o caixa, pela Wi-Fi da loja | o QR do totem, em Configurações do caixa; **nada de internet** |
| **Dona da loja** | o Firestore, pela internet | e-mail, senha e o vínculo com a loja (`docs/nuvem/configurar-firebase.md`) |

## Rodar

```bash
npm install
npx expo start          # app da dona no Expo Go (precisa do mobile/.env)
npx jest                # testes
npx tsc --noEmit        # tipos
```

## APK do totem (no notebook, sem EAS)

```bash
export JAVA_HOME=<JDK 17> ANDROID_HOME=~/Android/Sdk
npx expo prebuild --platform android --clean --no-install
(cd android && ./gradlew assembleRelease)
# sai em android/app/build/outputs/apk/release/app-release.apk
```

**Só para demonstração:** este APK sai assinado com a chave de depuração. O da
loja precisa da chave própria, guardada com cópia fora do notebook (sem ela não
se atualiza o app instalado) — decisão pendente no P7 (`docs/plano-fase-0.md`).

## O que é de demonstração

- **Estoque** (`src/dono/estoqueDemo.ts`, aba Estoque): saldos de exemplo,
  guardados só no celular. O estoque de verdade é a Fase 2, no caixa.
- Ainda há telas do garçom e do consumo no código (`telas/FluxoDoSalao.tsx`,
  `telas/FuncionariosTela.tsx`…), sem caminho na interface. Saem com o P2.
