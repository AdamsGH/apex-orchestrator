import React, { useEffect, useState } from 'react';
import { Card, Tag, Button, Collapse, Spin, Empty, Space, Badge } from 'antd';
import { ApiOutlined, LinkOutlined } from '@ant-design/icons';
import { ProjectConfig } from '../../config/projects';

interface OpenAPISpec {
  openapi: string;
  info: { title: string; version: string; description?: string };
  paths: Record<string, any>;
}

interface APISubTabProps {
  project: ProjectConfig;
}

export const APISubTab: React.FC<APISubTabProps> = ({ project }) => {
  const [spec, setSpec] = useState<OpenAPISpec | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchSpec = async () => {
      try {
        setLoading(true);
        const response = await fetch(`${project.apiDocsUrl?.replace('/docs', '/openapi.json') || 'http://localhost:8001/openapi.json'}`);
        if (!response.ok) throw new Error('Failed to fetch OpenAPI spec');
        const data = await response.json();
        setSpec(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unknown error');
      } finally {
        setLoading(false);
      }
    };

    if (project.apiDocsUrl) {
      fetchSpec();
    } else {
      setLoading(false);
      setError('No API docs URL configured for this project');
    }
  }, [project.apiDocsUrl]);

  const getMethodColor = (method: string) => {
    const colors: Record<string, string> = {
      'get': 'blue',
      'post': 'green',
      'put': 'orange',
      'patch': 'cyan',
      'delete': 'red',
    };
    return colors[method.toLowerCase()] || 'default';
  };

  const groupedEndpoints: Record<string, any[]> = {};

  if (spec?.paths) {
    Object.entries(spec.paths).forEach(([path, methods]) => {
      Object.entries(methods).forEach(([method, operation]: [string, any]) => {
        if (!['parameters', 'servers'].includes(method.toLowerCase())) {
          const tag = operation.tags?.[0] || 'Other';
          if (!groupedEndpoints[tag]) {
            groupedEndpoints[tag] = [];
          }
          groupedEndpoints[tag].push({
            path,
            method: method.toUpperCase(),
            operation,
          });
        }
      });
    });
  }

  if (loading) {
    return <Spin />;
  }

  if (error) {
    return <Empty description={`Error: ${error}`} />;
  }

  if (!spec) {
    return <Empty description="No API specification found" />;
  }

  return (
    <div>
      <Card
        title={
          <Space>
            <ApiOutlined />
            <span>{spec.info.title}</span>
            <Tag>{spec.info.version}</Tag>
          </Space>
        }
        extra={
          project.apiDocsUrl && (
            <Button
              type="primary"
              icon={<LinkOutlined />}
              href={project.apiDocsUrl}
              target="_blank"
            >
              Open Docs
            </Button>
          )
        }
        style={{ marginBottom: 16 }}
      >
        <p>{spec.info.description || 'No description available'}</p>
      </Card>

      <Collapse
        items={Object.entries(groupedEndpoints).map(([tag, endpoints]) => ({
          key: tag,
          label: `${tag} (${endpoints.length})`,
          children: (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(500px, 1fr))', gap: 16 }}>
              {endpoints.map((endpoint) => (
                <Card key={`${endpoint.method}-${endpoint.path}`} size="small">
                  <div style={{ marginBottom: 12 }}>
                    <Badge
                      color={getMethodColor(endpoint.method)}
                      text={
                        <span style={{ fontWeight: 'bold', fontFamily: 'monospace' }}>
                          {endpoint.method} {endpoint.path}
                        </span>
                      }
                    />
                  </div>
                  <p style={{ fontSize: 12, color: '#888' }}>
                    {endpoint.operation.summary || endpoint.operation.description || 'No description'}
                  </p>
                  {endpoint.operation.parameters?.length > 0 && (
                    <div>
                      <strong>Parameters:</strong>
                      <ul style={{ margin: 0, paddingLeft: 20 }}>
                        {endpoint.operation.parameters.map((param: any) => (
                          <li key={param.name} style={{ fontSize: 12 }}>
                            {param.name} <Tag>{param.in}</Tag>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </Card>
              ))}
            </div>
          ),
        }))}
      />
    </div>
  );
};
