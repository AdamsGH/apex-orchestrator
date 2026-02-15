export interface ProjectConfig {
  name: string;
  path: string;
  label: string;
  dockerComposePath?: string;
  gitRemoteUrl?: string;
  apiDocsUrl?: string;
}

export const PROJECTS: ProjectConfig[] = [
  {
    name: import.meta.env.VITE_PROJECT_NAME || 'workspace',
    path: '/workspace',
    label: import.meta.env.VITE_PROJECT_LABEL || 'Target Project',
    dockerComposePath: import.meta.env.VITE_PROJECT_DOCKER_COMPOSE_PATH || '/workspace/docker/docker-compose.yml',
    gitRemoteUrl: 'origin',
    apiDocsUrl: import.meta.env.VITE_PROJECT_API_DOCS_URL, // API целевого проекта (опционально)
  },
];

export const getProject = (name: string): ProjectConfig | undefined => {
  return PROJECTS.find(p => p.name === name);
};

export const shouldShowProjectSelector = (): boolean => {
  return PROJECTS.length > 1;
};

export const getDefaultProject = (): ProjectConfig => {
  return PROJECTS[0];
};
