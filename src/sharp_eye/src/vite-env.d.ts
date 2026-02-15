/// <reference types="vite/client" />

interface ImportMetaEnv {
  // Target project configuration
  readonly VITE_PROJECT_NAME?: string;
  readonly VITE_PROJECT_LABEL?: string;
  readonly VITE_PROJECT_API_DOCS_URL?: string;
  readonly VITE_PROJECT_DOCKER_COMPOSE_PATH?: string;
  readonly VITE_PROJECT_ENV_PATH?: string;
  // Add other env variables here as needed
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
