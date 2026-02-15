import React, { useEffect, useState } from "react";
import { Card, Collapse, Typography, Tag, Space, Descriptions, Spin, Empty, Button } from "antd";
import {
  ApiOutlined,
  SendOutlined,
  FileTextOutlined,
  DeleteOutlined,
  EditOutlined,
  LinkOutlined,
  ReloadOutlined,
} from "@ant-design/icons";

const { Text, Paragraph } = Typography;

interface OpenAPISpec {
  openapi: string;
  info: { title: string; version: string; description?: string };
  paths: Record<string, Record<string, any>>;
}

interface GroupedEndpoint {
  path: string;
  method: string;
  operation: any;
}

const getMethodColor = (method: string) => {
  const colors: Record<string, string> = {
    GET: "blue",
    POST: "green",
    PUT: "orange",
    PATCH: "cyan",
    DELETE: "red",
  };
  return colors[method] || "default";
};

const getMethodIcon = (method: string) => {
  switch (method) {
    case "GET":
      return <FileTextOutlined />;
    case "POST":
      return <SendOutlined />;
    case "DELETE":
      return <DeleteOutlined />;
    case "PUT":
    case "PATCH":
      return <EditOutlined />;
    default:
      return <ApiOutlined />;
  }
};

const getBaseUrl = () => {
  const host = window.location.hostname;
  return `${window.location.protocol}//${host}:7352`;
};

export const ApiDocsPage: React.FC = () => {
  const [spec, setSpec] = useState<OpenAPISpec | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSpec = async () => {
    try {
      setLoading(true);
      setError(null);
      const response = await fetch("/api/openapi.json");
      if (!response.ok) throw new Error(`Failed to fetch: ${response.status}`);
      const data = await response.json();
      setSpec(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSpec();
  }, []);

  if (loading) {
    return (
      <div style={{ textAlign: "center", padding: 64 }}>
        <Spin size="large" />
        <div style={{ marginTop: 16 }}>
          <Text type="secondary">Loading API specification...</Text>
        </div>
      </div>
    );
  }

  if (error || !spec) {
    return (
      <Empty
        description={error ? `Error: ${error}` : "No API specification found"}
      >
        <Button onClick={fetchSpec} icon={<ReloadOutlined />}>
          Retry
        </Button>
      </Empty>
    );
  }

  // Group endpoints by tag
  const grouped: Record<string, GroupedEndpoint[]> = {};
  Object.entries(spec.paths).forEach(([path, methods]) => {
    Object.entries(methods).forEach(([method, operation]: [string, any]) => {
      if (["parameters", "servers"].includes(method)) return;
      const tag = operation.tags?.[0] || "other";
      if (!grouped[tag]) grouped[tag] = [];
      grouped[tag].push({ path, method: method.toUpperCase(), operation });
    });
  });

  const baseUrl = getBaseUrl();
  const totalEndpoints = Object.values(grouped).reduce((sum, g) => sum + g.length, 0);

  return (
    <div>
      <Card
        style={{ marginBottom: 16 }}
        title={
          <Space>
            <ApiOutlined />
            <span>{spec.info.title}</span>
            <Tag>{spec.info.version}</Tag>
            <Tag color="blue">{totalEndpoints} endpoints</Tag>
          </Space>
        }
        extra={
          <Space>
            <Button
              icon={<ReloadOutlined />}
              onClick={fetchSpec}
              size="small"
            >
              Refresh
            </Button>
            <Button
              type="primary"
              icon={<LinkOutlined />}
              href={`${baseUrl}/docs`}
              target="_blank"
              size="small"
            >
              Swagger UI
            </Button>
            <Button
              icon={<LinkOutlined />}
              href={`${baseUrl}/redoc`}
              target="_blank"
              size="small"
            >
              ReDoc
            </Button>
          </Space>
        }
      >
        <Paragraph type="secondary" style={{ margin: 0 }}>
          {spec.info.description || "REST API"} &middot; Base URL:{" "}
          <Text code>{baseUrl}/api</Text>
        </Paragraph>
      </Card>

      <Collapse
        defaultActiveKey={Object.keys(grouped).slice(0, 1)}
        items={Object.entries(grouped).map(([tag, endpoints]) => ({
          key: tag,
          label: (
            <Space>
              <Text strong style={{ textTransform: "capitalize" }}>{tag}</Text>
              <Tag>{endpoints.length}</Tag>
            </Space>
          ),
          children: (
            <Collapse
              accordion={false}
              items={endpoints.map((ep) => ({
                key: `${ep.method}-${ep.path}`,
                label: (
                  <Space>
                    <Tag
                      color={getMethodColor(ep.method)}
                      icon={getMethodIcon(ep.method)}
                      style={{ minWidth: 70, textAlign: "center" }}
                    >
                      {ep.method}
                    </Tag>
                    <Text code style={{ fontSize: 13 }}>{ep.path}</Text>
                    {ep.operation.summary && (
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {ep.operation.summary}
                      </Text>
                    )}
                  </Space>
                ),
                children: (
                  <Space direction="vertical" style={{ width: "100%" }} size="middle">
                    {(ep.operation.description || ep.operation.summary) && (
                      <Paragraph style={{ margin: 0 }}>
                        {ep.operation.description || ep.operation.summary}
                      </Paragraph>
                    )}

                    {ep.operation.parameters?.length > 0 && (
                      <div>
                        <Text strong>Parameters:</Text>
                        <Descriptions bordered size="small" column={1} style={{ marginTop: 8 }}>
                          {ep.operation.parameters.map((param: any) => (
                            <Descriptions.Item
                              key={param.name}
                              label={
                                <Space>
                                  <Text code>{param.name}</Text>
                                  <Text type="secondary">
                                    ({param.schema?.type || "string"})
                                  </Text>
                                  {param.required && <Tag color="red">required</Tag>}
                                </Space>
                              }
                            >
                              {param.description || "—"}
                            </Descriptions.Item>
                          ))}
                        </Descriptions>
                      </div>
                    )}

                    {ep.operation.requestBody?.content?.["application/json"]?.schema?.properties && (
                      <div>
                        <Text strong>Request Body:</Text>
                        <Descriptions bordered size="small" column={1} style={{ marginTop: 8 }}>
                          {Object.entries(
                            ep.operation.requestBody.content["application/json"].schema.properties
                          ).map(([key, prop]: [string, any]) => (
                            <Descriptions.Item
                              key={key}
                              label={
                                <Space>
                                  <Text code>{key}</Text>
                                  <Text type="secondary">({prop.type || "object"})</Text>
                                  {ep.operation.requestBody.content["application/json"].schema.required?.includes(key) && (
                                    <Tag color="red">required</Tag>
                                  )}
                                </Space>
                              }
                            >
                              {prop.description || "—"}
                            </Descriptions.Item>
                          ))}
                        </Descriptions>
                      </div>
                    )}

                    {ep.operation.responses && (
                      <div>
                        <Text strong>Responses:</Text>
                        <div style={{ marginTop: 8 }}>
                          {Object.entries(ep.operation.responses)
                            .slice(0, 3)
                            .map(([code, resp]: [string, any]) => (
                              <Tag
                                key={code}
                                color={code.startsWith("2") ? "success" : code.startsWith("4") ? "warning" : "default"}
                                style={{ marginBottom: 4 }}
                              >
                                {code}: {resp.description || ""}
                              </Tag>
                            ))}
                        </div>
                      </div>
                    )}
                  </Space>
                ),
              }))}
            />
          ),
        }))}
      />
    </div>
  );
};
