import React, { useState } from 'react';
import { Select, Card, Tabs } from 'antd';
import { PROJECTS, shouldShowProjectSelector, getDefaultProject, ProjectConfig } from '../../config/projects';
import { APISubTab } from './APISubTab';
import { ContainersSubTab } from './ContainersSubTab';
import { GitSubTab } from './GitSubTab';
import { PRCommitSubTab } from './PRCommitSubTab';
import { EnvSubTab } from './EnvSubTab';
import { FolderOpenOutlined } from '@ant-design/icons';

interface FileChange {
  path: string;
  status: string;
  additions: number;
  deletions: number;
}

export const ProjectPage: React.FC = () => {
  const [selectedProject, setSelectedProject] = useState<ProjectConfig>(getDefaultProject());
  const [fileChanges, setFileChanges] = useState<FileChange[]>([]);

  const handleFileChangesUpdate = (changes: FileChange[]) => {
    setFileChanges(changes);
  };

  return (
    <div>
      <Card
        title={
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <FolderOpenOutlined />
            <span>Project Information</span>
          </div>
        }
        style={{ marginBottom: 16 }}
      >
        {shouldShowProjectSelector() && (
          <div style={{ marginBottom: 16 }}>
            <label style={{ marginRight: 12 }}>Select Project:</label>
            <Select
              value={selectedProject.name}
              onChange={(value) => {
                const project = PROJECTS.find(p => p.name === value);
                if (project) setSelectedProject(project);
              }}
              options={PROJECTS.map(p => ({ label: p.label, value: p.name }))}
              style={{ width: 200 }}
            />
          </div>
        )}

        <Tabs
          items={[
            {
              key: 'api',
              label: 'API',
              children: <APISubTab project={selectedProject} />,
            },
            {
              key: 'containers',
              label: 'Containers',
              children: <ContainersSubTab project={selectedProject} />,
            },
            {
              key: 'env',
              label: 'Environment',
              children: <EnvSubTab project={selectedProject} />,
            },
            {
              key: 'git',
              label: 'Git',
              children: <GitSubTab onFileChangesUpdate={handleFileChangesUpdate} />,
            },
            {
              key: 'pr-commit',
              label: 'PR / Commit',
              children: <PRCommitSubTab fileChanges={fileChanges} />,
            },
          ]}
        />
      </Card>
    </div>
  );
};
