import React, { useEffect, useState } from 'react';
import { Card, Tabs, Table, Tag, Space, Button, Spin, Empty, Descriptions } from 'antd';
import { DockerOutlined, ReloadOutlined } from '@ant-design/icons';
import { ProjectConfig } from '../../config/projects';

interface Service {
  name: string;
  image: string;
  ports: string[];
  environment: Record<string, string>;
  profile: string;
  status?: 'running' | 'stopped' | 'unknown';
}

interface DockerComposeData {
  success: boolean;
  project_name: string;
  profile: string;
  services: Record<string, Service>;
  profiles: string[];
  error?: string;
}

interface ContainersSubTabProps {
  project: ProjectConfig;
}

export const ContainersSubTab: React.FC<ContainersSubTabProps> = ({ project }) => {
  const [selectedProfile, setSelectedProfile] = useState<string>('all');
  const [services, setServices] = useState<Service[]>([]);
  const [dockerData, setDockerData] = useState<DockerComposeData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchDockerData = async () => {
    if (!project.dockerComposePath) {
      setError('No docker-compose.yml path configured');
      return;
    }

    try {
      setLoading(true);
      setError(null);

      const params = new URLSearchParams({
        project_name: project.name,
        docker_compose_path: project.dockerComposePath,
      });

      if (selectedProfile !== 'all') {
        params.append('profile', selectedProfile);
      }

      const response = await fetch(`/api/docker/compose?${params.toString()}`, {
        method: 'POST',
      });

      if (!response.ok) {
        throw new Error(`HTTP error: ${response.status}`);
      }

      const data: DockerComposeData = await response.json();

      if (data.error) {
        setError(data.error);
        setDockerData(null);
        setServices([]);
      } else {
        setDockerData(data);
        setServices(Object.values(data.services));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
      setDockerData(null);
      setServices([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchDockerData();
  }, [selectedProfile, project.name]);

  if (loading) {
    return <Spin />;
  }

  if (error) {
    return <Empty description={`Error: ${error}`} />;
  }

  if (!project.dockerComposePath) {
    return <Empty description="No docker-compose.yml configured for this project" />;
  }

  const profiles = dockerData?.profiles || [];
  const columns = [
    {
      title: 'Service',
      dataIndex: 'name',
      key: 'name',
      render: (text: string) => <strong>{text}</strong>,
    },
    {
      title: 'Image',
      dataIndex: 'image',
      key: 'image',
      render: (text: string) => <code style={{ fontSize: 11 }}>{text}</code>,
    },
    {
      title: 'Ports',
      dataIndex: 'ports',
      key: 'ports',
      render: (ports: string[]) => (
        <Space wrap size="small">
          {ports.length > 0 ? (
            ports.map((port, i) => <Tag key={i}>{port}</Tag>)
          ) : (
            <span style={{ color: '#888' }}>—</span>
          )}
        </Space>
      ),
    },
    {
      title: 'Profile',
      dataIndex: 'profile',
      key: 'profile',
      render: (profile: string) => <Tag color="blue">{profile}</Tag>,
    },
  ];

  return (
    <div>
      <Card
        title={<Space><DockerOutlined />Docker Compose Services</Space>}
        extra={
          <Button
            icon={<ReloadOutlined />}
            onClick={() => fetchDockerData()}
            loading={loading}
          >
            Refresh
          </Button>
        }
        style={{ marginBottom: 16 }}
      >
        <Tabs
          activeKey={selectedProfile}
          onChange={setSelectedProfile}
          items={[
            {
              key: 'all',
              label: `All Services (${services.length})`,
            },
            ...profiles.map(profile => ({
              key: profile,
              label: `${profile} (${services.filter(s => s.profile === profile).length})`,
            })),
          ]}
        />
      </Card>

      <Table<Service>
        dataSource={services}
        columns={columns}
        rowKey="name"
        size="small"
        pagination={false}
        expandable={{
          expandedRowRender: (service) => (
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label="Image">
                <code>{service.image}</code>
              </Descriptions.Item>
              {Object.entries(service.environment).length > 0 && (
                <Descriptions.Item label="Environment Variables">
                  <div>
                    {Object.entries(service.environment).map(([key, value]) => (
                      <div key={key} style={{ fontSize: 12, marginBottom: 4 }}>
                        <strong>{key}</strong>: {value}
                      </div>
                    ))}
                  </div>
                </Descriptions.Item>
              )}
            </Descriptions>
          ),
        }}
      />
    </div>
  );
};
