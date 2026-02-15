import { useState } from 'react';
import { useCustom, useCustomMutation } from '@refinedev/core';
import { ResultViewer } from './ResultViewer';
import {
  Card,
  Typography,
  Space,
  Button,
  Tag,
  Modal,
  Form,
  Input,
  Alert,
  Spin,
  Collapse,
  Descriptions,
  App,
  Table,
} from 'antd';
import {
  ApiOutlined,
  PlayCircleOutlined,
  CodeOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ReloadOutlined,
  BarsOutlined,
  FileTextOutlined,
} from '@ant-design/icons';
const { Title, Text, Paragraph } = Typography;
const { TextArea } = Input;

interface MCPTool {
  name: string;
  description: string;
  inputSchema: {
    type: string;
    properties: Record<string, any>;
    required?: string[];
  };
}

// Beautiful JSON renderer component
const JsonRenderer: React.FC<{ data: any; indent?: number }> = ({ data, indent = 0 }) => {
  const renderValue = (value: any, currentIndent: number): JSX.Element => {
    if (value === null) {
      return <span style={{ color: '#d19a66' }}>null</span>;
    }
    if (typeof value === 'boolean') {
      return <span style={{ color: '#d19a66' }}>{value.toString()}</span>;
    }
    if (typeof value === 'number') {
      return <span style={{ color: '#d19a66' }}>{value}</span>;
    }
    if (typeof value === 'string') {
      return <span style={{ color: '#98c379' }}>"{value}"</span>;
    }
    if (Array.isArray(value)) {
      if (value.length === 0) {
        return <span style={{ color: '#abb2bf' }}>[]</span>;
      }
      return (
        <div>
          <span style={{ color: '#abb2bf' }}>{'['}</span>
          {value.map((item, i) => (
            <div key={i} style={{ paddingLeft: `${(currentIndent + 1) * 16}px` }}>
              {renderValue(item, currentIndent + 1)}
              {i < value.length - 1 && <span style={{ color: '#abb2bf' }}>,</span>}
            </div>
          ))}
          <div style={{ paddingLeft: `${currentIndent * 16}px` }}>
            <span style={{ color: '#abb2bf' }}>{'}'}</span>
          </div>
        </div>
      );
    }
    if (typeof value === 'object') {
      const keys = Object.keys(value);
      if (keys.length === 0) {
        return <span style={{ color: '#abb2bf' }}>{'{ }'}</span>;
      }
      return (
        <div>
          <span style={{ color: '#abb2bf' }}>{'{'}</span>
          {keys.map((key, i) => (
            <div key={i} style={{ paddingLeft: `${(currentIndent + 1) * 16}px` }}>
              <span style={{ color: '#61afef' }}>"{key}"</span>
              <span style={{ color: '#abb2bf' }}>: </span>
              {renderValue(value[key], currentIndent + 1)}
              {i < keys.length - 1 && <span style={{ color: '#abb2bf' }}>,</span>}
            </div>
          ))}
          <div style={{ paddingLeft: `${currentIndent * 16}px` }}>
            <span style={{ color: '#abb2bf' }}>{'}'}</span>
          </div>
        </div>
      );
    }
    return <span>{String(value)}</span>;
  };

  return (
    <div
      style={{
        fontFamily: 'monospace',
        fontSize: 12,
        lineHeight: 1.6,
        color: '#abb2bf',
      }}
    >
      {renderValue(data, indent)}
    </div>
  );
};

// Parameters table view
const ParametersTable: React.FC<{ properties: Record<string, any>; required?: string[] }> = ({
  properties,
  required = [],
}) => {
  const columns = [
    {
      title: 'Parameter',
      dataIndex: 'name',
      key: 'name',
      render: (text: string) => (
        <div style={{ fontFamily: 'monospace', fontSize: 12 }}>
          {text}
          {required.includes(text) && (
            <Tag color="volcano" style={{ marginLeft: 8 }}>
              required
            </Tag>
          )}
        </div>
      ),
    },
    {
      title: 'Type',
      dataIndex: 'type',
      key: 'type',
      render: (text: string) => (
        <Tag color="cyan" style={{ fontFamily: 'monospace', fontSize: 11 }}>
          {text}
        </Tag>
      ),
    },
    {
      title: 'Description',
      dataIndex: 'description',
      key: 'description',
      render: (text: string) => <span style={{ color: 'rgba(255, 255, 255, 0.7)', fontSize: 12 }}>{text || '—'}</span>,
    },
  ];

  const data = Object.entries(properties).map(([name, schema]: [string, any]) => ({
    key: name,
    name,
    type: schema.type || 'any',
    description: schema.description || '',
  }));

  return (
    <Table
      columns={columns}
      dataSource={data}
      pagination={false}
      size="small"
      style={{ fontSize: 12 }}
      rowClassName={() => 'ant-table-row'}
    />
  );
};

// Toggle component for schema view
interface SchemaViewProps {
  inputSchema: any;
  required?: string[];
}

const SchemaViewer: React.FC<SchemaViewProps> = ({ inputSchema, required = [] }) => {
  const [viewMode, setViewMode] = useState<'table' | 'json'>('table');

  const toggleButtons = (
    <div style={{ display: 'flex', gap: 4 }}>
      <Button
        type={viewMode === 'table' ? 'primary' : 'default'}
        icon={<BarsOutlined />}
        size="small"
        onClick={() => setViewMode('table')}
        title="Table view"
        style={{
          borderColor: viewMode === 'table' ? '#1890ff' : 'rgba(255, 255, 255, 0.2)',
          color: viewMode === 'table' ? '#fff' : 'rgba(255, 255, 255, 0.5)',
        }}
      />
      <Button
        type={viewMode === 'json' ? 'primary' : 'default'}
        icon={<FileTextOutlined />}
        size="small"
        onClick={() => setViewMode('json')}
        title="JSON view"
        style={{
          borderColor: viewMode === 'json' ? '#1890ff' : 'rgba(255, 255, 255, 0.2)',
          color: viewMode === 'json' ? '#fff' : 'rgba(255, 255, 255, 0.5)',
        }}
      />
    </div>
  );

  return (
    <div>
      {viewMode === 'table' && inputSchema.properties ? (
        <div style={{ position: 'relative' }}>
          <div style={{ position: 'absolute', top: 8, right: 12, zIndex: 10 }}>
            {toggleButtons}
          </div>
          <ParametersTable properties={inputSchema.properties} required={required} />
        </div>
      ) : (
        <div
          style={{
            background: 'rgba(0, 0, 0, 0.3)',
            borderRadius: 4,
            padding: 12,
            maxHeight: 300,
            overflow: 'auto',
            display: 'flex',
            justifyContent: 'space-between',
            flexDirection: 'column',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 12, paddingRight: 4 }}>
            {toggleButtons}
          </div>
          <JsonRenderer data={inputSchema} />
        </div>
      )}
    </div>
  );
};

interface MCPStatus {
  connected: boolean;
  url: string;
  session_id?: string;
  tools_count?: number;
  error?: string;
}

export const MCPPage: React.FC = () => {
  const { message } = App.useApp();
  const [selectedTool, setSelectedTool] = useState<MCPTool | null>(null);
  const [callModalOpen, setCallModalOpen] = useState(false);
  const [callResult, setCallResult] = useState<any>(null);
  const [form] = Form.useForm();

  // Fetch MCP status
  const { data: statusData, refetch: refetchStatus } = useCustom<MCPStatus>({
    url: '/api/mcp/status',
    method: 'get',
    queryOptions: {
      refetchInterval: 10000, // Refresh every 10 seconds
    },
  });

  const status = statusData?.data;

  // Fetch available tools
  const {
    data: toolsData,
    isLoading: toolsLoading,
    refetch: refetchTools,
  } = useCustom<{ tools: MCPTool[] }>({
    url: '/api/mcp/tools',
    method: 'get',
  });

  const tools = toolsData?.data?.tools || [];

  // Call tool mutation
  const { mutate: callTool, isLoading: isCallingTool } = useCustomMutation();

  const handleCallTool = (tool: MCPTool) => {
    setSelectedTool(tool);
    setCallResult(null);
    form.resetFields();
    setCallModalOpen(true);
  };

  const handleSubmitCall = async () => {
    try {
      const values = await form.validateFields();

      // Parse arguments from JSON string if provided
      let arguments_obj: any = {};

      for (const [key, value] of Object.entries(values)) {
        if (typeof value === 'string' && (value.startsWith('{') || value.startsWith('['))) {
          try {
            arguments_obj[key] = JSON.parse(value);
          } catch {
            arguments_obj[key] = value;
          }
        } else {
          arguments_obj[key] = value;
        }
      }

      callTool(
        {
          url: '/api/mcp/tools/call',
          method: 'post',
          values: {
            tool_name: selectedTool?.name,
            arguments: arguments_obj,
          },
        },
        {
          onSuccess: (data: any) => {
            message.success(`Tool "${selectedTool?.name}" executed successfully`);
            setCallResult(data.data);
          },
          onError: (error: any) => {
            message.error(error?.message || 'Failed to call tool');
            setCallResult({ error: error?.message || 'Failed to call tool' });
          },
        }
      );
    } catch (error) {
      message.error('Please fill in all required fields');
    }
  };

  const renderInputField = (propName: string, propSchema: any, required: boolean) => {
    const isObject = propSchema.type === 'object' || propSchema.type === 'array';

    return (
      <Form.Item
        key={propName}
        name={propName}
        label={
          <Space>
            <Text>{propName}</Text>
            {required && <Tag color="red">Required</Tag>}
            {propSchema.type && <Tag color="blue">{propSchema.type}</Tag>}
          </Space>
        }
        rules={[{ required, message: `${propName} is required` }]}
        tooltip={propSchema.description}
      >
        {isObject ? (
          <TextArea rows={4} placeholder={`Enter ${propSchema.type} (JSON format)`} />
        ) : (
          <Input placeholder={propSchema.description || `Enter ${propName}`} />
        )}
      </Form.Item>
    );
  };

  return (
    <div style={{ padding: 24 }}>
      <Space direction="vertical" size="large" style={{ width: '100%' }}>
        {/* Header with status */}
        <Card>
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
              }}
            >
              <Title level={4} style={{ margin: 0 }}>
                MCP Tools Explorer
              </Title>

              <Space>
                <Button
                  icon={<ReloadOutlined />}
                  onClick={() => {
                    refetchStatus();
                    refetchTools();
                  }}
                >
                  Refresh
                </Button>
              </Space>
            </div>

            {/* Status card */}
            <Alert
              message={
                <Space>
                  {status?.connected ? (
                    <CheckCircleOutlined style={{ color: '#52c41a' }} />
                  ) : (
                    <CloseCircleOutlined style={{ color: '#ff4d4f' }} />
                  )}
                  <Text strong>MCP Server {status?.connected ? 'Connected' : 'Disconnected'}</Text>
                </Space>
              }
              description={
                <Descriptions size="small" column={1}>
                  <Descriptions.Item label="URL">{status?.url}</Descriptions.Item>
                  {status?.session_id && (
                    <Descriptions.Item label="Session ID">
                      <Text code>{status.session_id}</Text>
                    </Descriptions.Item>
                  )}
                  {status?.tools_count !== undefined && (
                    <Descriptions.Item label="Available Tools">
                      {status.tools_count}
                    </Descriptions.Item>
                  )}
                  {status?.error && (
                    <Descriptions.Item label="Error">
                      <Text type="danger">{status.error}</Text>
                    </Descriptions.Item>
                  )}
                </Descriptions>
              }
              type={status?.connected ? 'success' : 'error'}
              showIcon={false}
            />
          </Space>
        </Card>

        {/* Tools list */}
        <Card title={`Available Tools (${tools.length})`}>
          {toolsLoading ? (
            <div style={{ textAlign: 'center', padding: 48 }}>
              <Spin size="large" />
              <div style={{ marginTop: 16 }}>
                <Text>Loading tools...</Text>
              </div>
            </div>
          ) : (
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
              {tools.map((tool) => (
                <Card
                  key={tool.name}
                  style={{
                    background: 'rgba(255, 255, 255, 0.02)',
                    border: '1px solid rgba(255, 255, 255, 0.08)',
                    transition: 'all 0.3s ease',
                    cursor: 'pointer',
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.border = '1px solid rgba(255, 255, 255, 0.15)';
                    e.currentTarget.style.background = 'rgba(255, 255, 255, 0.04)';
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.border = '1px solid rgba(255, 255, 255, 0.08)';
                    e.currentTarget.style.background = 'rgba(255, 255, 255, 0.02)';
                  }}
                >
                  <Space direction="vertical" style={{ width: '100%' }} size="small">
                    {/* Header with name and params count */}
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'flex-start',
                        gap: 16,
                      }}
                    >
                      <div style={{ flex: 1 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 8 }}>
                          <ApiOutlined style={{ fontSize: 20, color: '#1890ff' }} />
                          <Text
                            strong
                            style={{
                              fontSize: 16,
                              fontFamily: 'monospace',
                              color: '#fff',
                            }}
                          >
                            {tool.name}
                          </Text>
                          {(tool.inputSchema?.required?.length ?? 0) > 0 && (
                            <Tag color="volcano" style={{ margin: 0 }}>
                              {tool.inputSchema?.required?.length ?? 0} required
                            </Tag>
                          )}
                        </div>
                        <Paragraph
                          ellipsis={{ rows: 2, expandable: true }}
                          style={{ marginBottom: 0, color: 'rgba(255, 255, 255, 0.65)' }}
                        >
                          {tool.description}
                        </Paragraph>
                      </div>
                      <Button
                        type="default"
                        icon={<PlayCircleOutlined />}
                        onClick={() => handleCallTool(tool)}
                        disabled={!status?.connected}
                        style={{
                          height: 40,
                          borderColor: 'rgba(255, 255, 255, 0.15)',
                          color: status?.connected ? '#1890ff' : 'rgba(255, 255, 255, 0.45)',
                        }}
                        onMouseEnter={(e) => {
                          if (status?.connected) {
                            e.currentTarget.style.borderColor = '#1890ff';
                            e.currentTarget.style.color = '#fff';
                            e.currentTarget.style.background = 'rgba(24, 144, 255, 0.1)';
                          }
                        }}
                        onMouseLeave={(e) => {
                          e.currentTarget.style.borderColor = 'rgba(255, 255, 255, 0.15)';
                          e.currentTarget.style.color = status?.connected ? '#1890ff' : 'rgba(255, 255, 255, 0.45)';
                          e.currentTarget.style.background = 'transparent';
                        }}
                      >
                        Call
                      </Button>
                    </div>

                    {/* Parameters info */}
                    {tool.inputSchema?.properties && Object.keys(tool.inputSchema.properties).length > 0 && (
                      <div
                        style={{
                          fontSize: 12,
                          color: 'rgba(255, 255, 255, 0.45)',
                          paddingLeft: 32,
                        }}
                      >
                        <span>
                          {Object.keys(tool.inputSchema.properties).length} parameters
                          {(tool.inputSchema?.required?.length ?? 0) > 0 && (
                            <span> ({tool.inputSchema?.required?.length ?? 0} required)</span>
                          )}
                        </span>
                      </div>
                    )}

                    {/* Schema */}
                    {tool.inputSchema?.properties && Object.keys(tool.inputSchema.properties).length > 0 && (
                      <Collapse
                        ghost
                        items={[
                          {
                            key: `schema-${tool.name}`,
                            label: (
                              <Text type="secondary" style={{ fontSize: 12 }}>
                                <CodeOutlined /> Parameters Schema
                              </Text>
                            ),
                            children: (
                              <SchemaViewer
                                inputSchema={tool.inputSchema}
                                required={tool.inputSchema?.required}
                              />
                            ),
                          },
                        ]}
                      />
                    )}
                  </Space>
                </Card>
              ))}
            </Space>
          )}
        </Card>
      </Space>

      {/* Call tool modal */}
      <Modal
        title={
          <Space>
            <ApiOutlined />
            <span>Call Tool: {selectedTool?.name}</span>
          </Space>
        }
        open={callModalOpen}
        onCancel={() => {
          setCallModalOpen(false);
          setCallResult(null);
        }}
        width={800}
        footer={[
          <Button key="cancel" onClick={() => setCallModalOpen(false)}>
            Close
          </Button>,
          <Button
            key="submit"
            type="primary"
            icon={<PlayCircleOutlined />}
            onClick={handleSubmitCall}
            loading={isCallingTool}
          >
            Execute
          </Button>,
        ]}
      >
        <Space direction="vertical" size="large" style={{ width: '100%' }}>
          {/* Description */}
          {selectedTool?.description && (
            <Alert
              message="Tool Description"
              description={selectedTool.description}
              type="info"
              showIcon
            />
          )}

          {/* Input form */}
          <Form form={form} layout="vertical">
            {selectedTool?.inputSchema?.properties &&
              Object.entries(selectedTool.inputSchema.properties).map(
                ([propName, propSchema]: [string, any]) =>
                  renderInputField(
                    propName,
                    propSchema,
                    selectedTool.inputSchema.required?.includes(propName) || false
                  )
              )}
          </Form>

          {/* Result */}
          {callResult && (
            <div>
              <Text strong>Result:</Text>
              <div style={{ marginTop: 8 }}>
                <ResultViewer result={callResult} />
              </div>
            </div>
          )}
        </Space>
      </Modal>
    </div>
  );
};
