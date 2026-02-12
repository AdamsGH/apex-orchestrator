import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export const CONFIG = {
  root: process.env.WORKSPACE_ROOT || path.resolve(__dirname, '../../..'),
  paths: {
    backend: {
      models: 'src/database/models.py',
      repositories: 'src/database/repositories',
      apiRouters: 'src/api/routers',
      apiModels: 'src/api/models.py',
      apiMain: 'src/api/main.py',
      botHandlers: 'src/bot/handlers',
      botWebhook: 'src/bot/webhook.py',
      botMain: 'src/bot/main.py',
      botI18n: 'src/bot/i18n/locales',
      config: 'src/config.py',
      migrations: 'src/migrations/versions',
    },
    frontend: {
      types: ['frontend/src/shared/types', 'frontend/src/types'],
      features: 'frontend/src/features',
      src: 'frontend/src',
      sharedApi: 'frontend/src/shared/api',
      sharedComponents: 'frontend/src/shared/components',
      sharedHooks: 'frontend/src/shared/hooks',
      i18n: 'frontend/src/i18n/locales',
      routerCandidates: [
        'frontend/src/router.ts',
        'frontend/src/router.tsx',
        'frontend/src/routes.ts',
        'frontend/src/routes.tsx',
        'frontend/src/main.tsx',
        'frontend/src/App.tsx',
      ],
    },
    docker: 'docker/docker-compose.yml',
    justfile: 'docker/justfile',
  },
  log: {
    file: path.join(__dirname, 'mcp-server.log'),
    slowThresholdMs: 100,
  },
} as const;
