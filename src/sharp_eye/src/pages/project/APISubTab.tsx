import React, { useEffect, useState } from 'react';
import { Card, Tag, Button, Collapse, Spin, Empty, Space, Descriptions, Typography } from 'antd';
import { ApiOutlined, LinkOutlined, SendOutlined, FileTextOutlined, DeleteOutlined } from '@ant-design/icons';
import { ProjectConfig } from '../../config/projects';

const { Text, Paragraph } = Typography;

interface OpenAPIServer {
  url: string;
  description?: string;
}

interface OpenAPISpec {
  openapi: string;
  info: { title: string; version: string; description?: string };
  paths: Record<string, any>;
  servers?: OpenAPIServer[];
}

interface APISubTabProps {
  project: ProjectConfig;
}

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

const getMethodIcon = (method: string) => {
  switch (method.toUpperCase()) {
    case 'GET':
      return <FileTextOutlined />;
    case 'POST':
      return <SendOutlined />;
    case 'DELETE':
      return <DeleteOutlined />;
    default:
      return <ApiOutlined />;
  }
};

const DEFAULT_OPENAPI_PATH = '/openapi.json';
const DEFAULT_BASE_URL = 'http://localhost:7352/api';

const getDynamicApiUrl = (apiDocsUrl?: string) => {
  if (!apiDocsUrl) return null;

  // Динамически заменяем localhost на текущий IP адрес
  const currentHost = window.location.hostname;
  return apiDocsUrl.replace(/localhost|127\.0\.0\.1/, currentHost);
};

export const APISubTab: React.FC<APISubTabProps> = ({ project }) => {
  const [spec, setSpec] = useState<OpenAPISpec | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchSpec = async () => {
      try {
        setLoading(true);

        // Get API docs URL from project config
        if (!project.apiDocsUrl) {
          throw new Error('API docs URL not configured for this project');
        }

        // Convert /docs to /openapi.json
        const specUrl = project.apiDocsUrl.replace(/\/docs\/?$/, DEFAULT_OPENAPI_PATH);

        const response = await fetch(specUrl);
        if (!response.ok) throw new Error(`Failed to fetch OpenAPI spec: ${response.status}`);
        const data = await response.json();
        setSpec(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unknown error');
      } finally {
        setLoading(false);
      }
    };

    fetchSpec();
  }, [project.apiDocsUrl]);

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

  const dynamicApiUrl = getDynamicApiUrl(project.apiDocsUrl);

  // Get base URL from OpenAPI spec, or derive from apiDocsUrl
  let baseUrl = spec.servers?.[0]?.url;

  if (!baseUrl && project.apiDocsUrl) {
    // Derive base URL from docs URL: http://localhost:8001/api/docs -> http://localhost:8001/api
    baseUrl = project.apiDocsUrl.replace(/\/docs\/?$/, '').replace(/\/api\/docs\/?$/, '/api');
  }

  if (!baseUrl) {
    baseUrl = 'Not specified in OpenAPI spec';
  } else {
    // Replace localhost with actual hostname for network access
    const currentHost = window.location.hostname;
    baseUrl = baseUrl
      .replace(/localhost|127\.0\.0\.1/g, currentHost)
      .replace(/https?:\/\/([^:]+):(\d+)/, `${window.location.protocol}//$1:$2`);

    // Clean up URL - remove trailing slashes and duplicate /api
    baseUrl = baseUrl
      .replace(/\/api\/api/g, '/api')  // Remove duplicate /api
      .replace(/\/+$/, '');  // Remove trailing slashes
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
          dynamicApiUrl && (
            <Button
              type="primary"
              icon={<LinkOutlined />}
              href={dynamicApiUrl}
              target="_blank"
            >
              Open Docs
            </Button>
          )
        }
        style={{ marginBottom: 16 }}
      >
        <p>{spec.info.description || 'No description available'}</p>
        <Paragraph type="secondary">
          Base URL: <Text code>{baseUrl}</Text>
        </Paragraph>
      </Card>

      <Collapse
        items={Object.entries(groupedEndpoints).map(([tag, endpoints]) => ({
          key: tag,
          label: `${tag} (${endpoints.length})`,
          children: (
            <Collapse
              items={endpoints.map((endpoint) => ({
                key: `${endpoint.method}-${endpoint.path}`,
                label: (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Tag color={getMethodColor(endpoint.method)} icon={getMethodIcon(endpoint.method)}>
                      {endpoint.method}
                    </Tag>
                    <Text code style={{ fontSize: 14 }}>{endpoint.path}</Text>
                    {endpoint.operation.summary && (
                      <Text type="secondary" style={{ fontSize: 12, marginLeft: 8 }}>
                        {endpoint.operation.summary}
                      </Text>
                    )}
                  </div>
                ),
                children: (
                  <Space direction="vertical" style={{ width: '100%' }} size="middle">
                    <div>
                      <Text strong>Description:</Text>
                      <Paragraph style={{ marginTop: 8, marginBottom: 0 }}>
                        {endpoint.operation.description || endpoint.operation.summary || 'No description'}
                      </Paragraph>
                    </div>

                    {endpoint.operation.parameters?.length > 0 && (
                      <div>
                        <Text strong>Parameters:</Text>
                        <Descriptions
                          bordered
                          size="small"
                          column={1}
                          style={{ marginTop: 8 }}
                        >
                          {endpoint.operation.parameters.map((param: any) => (
                            <Descriptions.Item
                              key={param.name}
                              label={
                                <Space>
                                  <Text code>{param.name}</Text>
                                  <Text type="secondary">({param.schema?.type || 'string'})</Text>
                                  {param.required && <Tag color="red">Required</Tag>}
                                </Space>
                              }
                            >
                              {param.description || param.schema?.description || 'No description'}
                            </Descriptions.Item>
                          ))}
                        </Descriptions>
                      </div>
                    )}

                    {endpoint.operation.requestBody?.content && (
                      <div>
                        <Text strong>Request Body:</Text>
                        {endpoint.operation.requestBody.content['application/json']?.schema?.properties && (
                          <Descriptions
                            bordered
                            size="small"
                            column={1}
                            style={{ marginTop: 8 }}
                          >
                            {Object.entries(endpoint.operation.requestBody.content['application/json'].schema.properties).map(([key, prop]: [string, any]) => (
                              <Descriptions.Item
                                key={key}
                                label={
                                  <Space>
                                    <Text code>{key}</Text>
                                    <Text type="secondary">({prop.type || 'unknown'})</Text>
                                    {endpoint.operation.requestBody.content['application/json'].schema.required?.includes(key) && (
                                      <Tag color="red">Required</Tag>
                                    )}
                                  </Space>
                                }
                              >
                                {prop.description || 'No description'}
                              </Descriptions.Item>
                            ))}
                          </Descriptions>
                        )}
                      </div>
                    )}

                    {endpoint.operation.responses && (
                      <div>
                        <Text strong>
                          Responses: {Object.entries(endpoint.operation.responses).length > 2 ? `(showing 1-2 of ${Object.entries(endpoint.operation.responses).length})` : ''}
                        </Text>
                        <div style={{ marginTop: 8 }}>
                          {Object.entries(endpoint.operation.responses).slice(0, 2).map(([code, response]: [string, any]) => (
                            <Card size="small" key={code} style={{ marginBottom: 8 }}>
                              <Text code>{code}</Text>
                              {response.description && (
                                <Paragraph style={{ marginTop: 8, marginBottom: 0, fontSize: 12 }}>
                                  {response.description}
                                </Paragraph>
                              )}
                            </Card>
                          ))}
                        </div>
                      </div>
                    )}
                  </Space>
                ),
              }))}
              accordion={false}
            />
          ),
        }))}
      />
    </div>
  );
};
