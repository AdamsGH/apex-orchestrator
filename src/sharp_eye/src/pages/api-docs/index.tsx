import { Card, Collapse, Typography, Tag, Space, Descriptions } from "antd";
import {
  ApiOutlined,
  SendOutlined,
  FileTextOutlined,
  DeleteOutlined,
} from "@ant-design/icons";

const { Title, Text, Paragraph } = Typography;
const { Panel } = Collapse;

interface Endpoint {
  method: "GET" | "POST" | "DELETE";
  path: string;
  description: string;
  params?: { name: string; type: string; required: boolean; description: string }[];
  body?: { name: string; type: string; required: boolean; description: string }[];
  response: string;
  example?: string;
}

const endpoints: Endpoint[] = [
  {
    method: "GET",
    path: "/health",
    description: "Health check endpoint",
    response: '{ "status": "ok" }',
  },
  {
    method: "POST",
    path: "/tasks",
    description: "Create a new task",
    body: [
      { name: "description", type: "string", required: true, description: "Task description in natural language" },
      { name: "dry_run", type: "boolean", required: false, description: "If true, only analyze and decompose (default: false)" },
    ],
    response: '{ "run_id": "uuid", "status": "analyzing" }',
    example: '{\n  "description": "Add CRUD endpoints for Playlist",\n  "dry_run": false\n}',
  },
  {
    method: "GET",
    path: "/tasks/{id}",
    description: "Get task details by run_id",
    params: [
      { name: "id", type: "string", required: true, description: "Run ID (UUID)" },
    ],
    response: '{ "run_id": "uuid", "task_description": "...", "status": "done", "subtasks": [...], ... }',
  },
  {
    method: "DELETE",
    path: "/tasks/{id}",
    description: "Cancel a running task (not yet implemented)",
    params: [
      { name: "id", type: "string", required: true, description: "Run ID (UUID)" },
    ],
    response: '{ "message": "Cancellation requested" }',
  },
  {
    method: "GET",
    path: "/runs",
    description: "List all runs",
    response: '[{ "run_id": "uuid", "task_description": "...", "status": "done", ... }]',
  },
  {
    method: "GET",
    path: "/runs/{id}",
    description: "Get run details (alias for /tasks/{id})",
    params: [
      { name: "id", type: "string", required: true, description: "Run ID (UUID)" },
    ],
    response: '{ "run_id": "uuid", "task_description": "...", "status": "done", ... }',
  },
  {
    method: "GET",
    path: "/stream/{run_id}",
    description: "Server-Sent Events (SSE) stream for real-time updates",
    params: [
      { name: "run_id", type: "string", required: true, description: "Run ID (UUID)" },
    ],
    response: 'SSE stream: { "type": "message", "data": { "message": "..." } }',
  },
  {
    method: "GET",
    path: "/skills",
    description: "List available skill files",
    response: '[{ "name": "skill_name.md", "path": "/path/to/skill.md" }]',
  },
  {
    method: "GET",
    path: "/stats",
    description: "Get aggregated statistics",
    response: '{ "total_runs": 10, "successful": 8, "failed": 2, "total_cost": 0.123, "avg_duration": 45.2 }',
  },
  {
    method: "GET",
    path: "/graph",
    description: "Get the default graph structure (analyze → decompose → execute → validate → commit)",
    response: '{ "nodes": [...], "edges": [...] }',
  },
  {
    method: "GET",
    path: "/graph/{run_id}",
    description: "Get graph structure for a specific run with current node highlighted",
    params: [
      { name: "run_id", type: "string", required: true, description: "Run ID (UUID)" },
    ],
    response: '{ "nodes": [...], "edges": [...], "current_node": "validating" }',
  },
];

const getMethodColor = (method: string) => {
  switch (method) {
    case "GET":
      return "blue";
    case "POST":
      return "green";
    case "DELETE":
      return "red";
    default:
      return "default";
  }
};

const getMethodIcon = (method: string) => {
  switch (method) {
    case "GET":
      return <FileTextOutlined />;
    case "POST":
      return <SendOutlined />;
    case "DELETE":
      return <DeleteOutlined />;
    default:
      return <ApiOutlined />;
  }
};

export const ApiDocsPage: React.FC = () => {
  return (
    <div>
      <Title level={4}>
        <ApiOutlined /> API Documentation
      </Title>

      <Paragraph type="secondary">
        APEX Orchestrator provides a RESTful API for task management and monitoring.
        Base URL: <Text code>http://localhost:7352/api</Text>
      </Paragraph>

      <Collapse
        defaultActiveKey={["0"]}
        accordion={false}
        style={{ marginTop: 16 }}
      >
        {endpoints.map((endpoint, index) => (
          <Panel
            key={index}
            header={
              <Space>
                <Tag color={getMethodColor(endpoint.method)} icon={getMethodIcon(endpoint.method)}>
                  {endpoint.method}
                </Tag>
                <Text code>{endpoint.path}</Text>
                <Text type="secondary">{endpoint.description}</Text>
              </Space>
            }
          >
            <Space direction="vertical" style={{ width: "100%" }} size="middle">
              <div>
                <Text strong>Description:</Text>
                <Paragraph style={{ marginTop: 8 }}>{endpoint.description}</Paragraph>
              </div>

              {endpoint.params && endpoint.params.length > 0 && (
                <div>
                  <Text strong>URL Parameters:</Text>
                  <Descriptions
                    bordered
                    size="small"
                    column={1}
                    style={{ marginTop: 8 }}
                  >
                    {endpoint.params.map((param) => (
                      <Descriptions.Item
                        key={param.name}
                        label={
                          <Space>
                            <Text code>{param.name}</Text>
                            <Text type="secondary">({param.type})</Text>
                            {param.required && <Tag color="red">Required</Tag>}
                          </Space>
                        }
                      >
                        {param.description}
                      </Descriptions.Item>
                    ))}
                  </Descriptions>
                </div>
              )}

              {endpoint.body && endpoint.body.length > 0 && (
                <div>
                  <Text strong>Request Body:</Text>
                  <Descriptions
                    bordered
                    size="small"
                    column={1}
                    style={{ marginTop: 8 }}
                  >
                    {endpoint.body.map((field) => (
                      <Descriptions.Item
                        key={field.name}
                        label={
                          <Space>
                            <Text code>{field.name}</Text>
                            <Text type="secondary">({field.type})</Text>
                            {field.required && <Tag color="red">Required</Tag>}
                          </Space>
                        }
                      >
                        {field.description}
                      </Descriptions.Item>
                    ))}
                  </Descriptions>
                </div>
              )}

              {endpoint.example && (
                <div>
                  <Text strong>Example Request:</Text>
                  <Card size="small" style={{ marginTop: 8 }}>
                    <pre
                      style={{
                        margin: 0,
                        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
                        fontSize: 12,
                      }}
                    >
                      {endpoint.example}
                    </pre>
                  </Card>
                </div>
              )}

              <div>
                <Text strong>Response:</Text>
                <Card size="small" style={{ marginTop: 8 }}>
                  <pre
                    style={{
                      margin: 0,
                      fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
                      fontSize: 12,
                    }}
                  >
                    {endpoint.response}
                  </pre>
                </Card>
              </div>
            </Space>
          </Panel>
        ))}
      </Collapse>

      <Card
        title="Task Status Values"
        size="small"
        style={{ marginTop: 16 }}
      >
        <Space wrap>
          <Tag>analyzing</Tag>
          <Tag>decomposing</Tag>
          <Tag>reviewing</Tag>
          <Tag>executing</Tag>
          <Tag>validating</Tag>
          <Tag>committing</Tag>
          <Tag color="success">done</Tag>
          <Tag color="error">failed</Tag>
        </Space>
      </Card>
    </div>
  );
};
