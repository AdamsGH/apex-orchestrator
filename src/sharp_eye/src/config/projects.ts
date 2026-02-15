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
    name: 'memes-bot',
    path: '/home/adams/projects/memes-bot',
    label: 'Memes Bot',
    dockerComposePath: './docker/docker-compose.yml',
    gitRemoteUrl: 'origin',
    apiDocsUrl: 'http://localhost:8001/api/docs',
  },
  // Future projects can be added here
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
