/**
 * Completa o `app.json` com o que não vai para o repositório.
 *
 * A configuração Web do Firebase do app da dona vem do `mobile/.env` (fora do
 * git; modelo em `mobile/.env.example`). Sem ela o app da dona abre a tela que
 * diz qual campo falta (`src/dono/configuracao.ts`); o totem não usa Firebase.
 */
module.exports = ({ config }) => ({
  ...config,
  extra: {
    ...config.extra,
    firebase: {
      apiKey: process.env.EXPO_PUBLIC_FIREBASE_API_KEY ?? '',
      authDomain: process.env.EXPO_PUBLIC_FIREBASE_AUTH_DOMAIN ?? '',
      projectId: process.env.EXPO_PUBLIC_FIREBASE_PROJECT_ID ?? '',
      appId: process.env.EXPO_PUBLIC_FIREBASE_APP_ID ?? '',
    },
  },
});
