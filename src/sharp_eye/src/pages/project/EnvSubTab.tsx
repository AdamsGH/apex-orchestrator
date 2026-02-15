import React, { useEffect, useState } from 'react';
import { Card, Table, Button, Modal, Form, Input, message, Space, Spin, Empty, Divider, Tag, Alert, Tooltip } from 'antd';
import { EditOutlined, DeleteOutlined, PlusOutlined, ReloadOutlined, EyeOutlined, EyeInvisibleOutlined } from '@ant-design/icons';
import { ProjectConfig } from '../../config/projects';

interface EnvVariable {
  name: string;
  value: string;
  masked?: boolean;
}

interface EnvSubTabProps {
  project: ProjectConfig;
}

interface EnvFileInfo {
  path: string;
  exists: boolean;
  is_readable: boolean;
  is_writable: boolean;
}

const SENSITIVE_KEYS = ['PASSWORD', 'SECRET', 'TOKEN', 'KEY', 'API_KEY', 'PRIVATE_KEY', 'AUTH'];

const isSensitive = (key: string): boolean => {
  return SENSITIVE_KEYS.some(sensitive => key.toUpperCase().includes(sensitive));
};

const maskValue = (value: string, masked: boolean): string => {
  if (!masked) return value;
  return value ? '*'.repeat(Math.min(value.length, 10)) : '';
};

export const EnvSubTab: React.FC<EnvSubTabProps> = ({ project }) => {
  const [envVars, setEnvVars] = useState<EnvVariable[]>([]);
  const [envFileInfo, setEnvFileInfo] = useState<EnvFileInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isModalVisible, setIsModalVisible] = useState(false);
  const [editingVar, setEditingVar] = useState<EnvVariable | null>(null);
  const [form] = Form.useForm();
  const [visibleVars, setVisibleVars] = useState<Set<string>>(new Set());

  const fetchEnvFileInfo = async () => {
    try {
      const response = await fetch('/api/config/env/info');
      if (response.ok) {
        const data = await response.json();
        setEnvFileInfo(data);
      }
    } catch (err) {
      console.error('Failed to fetch env file info:', err);
    }
  };

  const fetchEnvVars = async () => {
    try {
      setLoading(true);
      setError(null);
      const response = await fetch('/api/config/env');
      if (!response.ok) throw new Error('Failed to fetch environment variables');
      const data = await response.json();

      // Transform to our format and mark sensitive keys
      const vars = Object.entries(data).map(([name, value]: [string, any]) => ({
        name,
        value: String(value),
        masked: isSensitive(name),
      }));

      setEnvVars(vars.sort((a, b) => a.name.localeCompare(b.name)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchEnvVars();
    fetchEnvFileInfo();
  }, []);

  const handleEdit = (record: EnvVariable) => {
    setEditingVar(record);
    form.setFieldsValue({ name: record.name, value: record.value });
    setIsModalVisible(true);
  };

  const handleDelete = async (name: string) => {
    Modal.confirm({
      title: 'Delete Variable',
      content: `Are you sure you want to delete ${name}?`,
      okText: 'Delete',
      okType: 'danger',
      onOk: async () => {
        try {
          const response = await fetch(`/api/config/env/${name}`, { method: 'DELETE' });
          if (!response.ok) throw new Error('Failed to delete');
          message.success(`${name} deleted`);
          setEnvVars(envVars.filter(v => v.name !== name));
        } catch (err) {
          message.error(err instanceof Error ? err.message : 'Failed to delete');
        }
      },
    });
  };

  const handleSave = async (values: { name: string; value: string }) => {
    try {
      const response = await fetch('/api/config/env', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(values),
      });

      if (!response.ok) throw new Error('Failed to save');

      message.success(`${values.name} saved`);
      setIsModalVisible(false);
      form.resetFields();
      setEditingVar(null);

      // Update local state
      const existingIndex = envVars.findIndex(v => v.name === values.name);
      const newVar: EnvVariable = {
        name: values.name,
        value: values.value,
        masked: isSensitive(values.name),
      };

      if (existingIndex >= 0) {
        const updated = [...envVars];
        updated[existingIndex] = newVar;
        setEnvVars(updated.sort((a, b) => a.name.localeCompare(b.name)));
      } else {
        setEnvVars([...envVars, newVar].sort((a, b) => a.name.localeCompare(b.name)));
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Failed to save');
    }
  };

  const toggleVisibility = (name: string) => {
    const newVisible = new Set(visibleVars);
    if (newVisible.has(name)) {
      newVisible.delete(name);
    } else {
      newVisible.add(name);
    }
    setVisibleVars(newVisible);
  };

  const columns = [
    {
      title: 'Variable Name',
      dataIndex: 'name',
      key: 'name',
      width: '30%',
      render: (text: string) => (
        <Space>
          <code style={{ fontSize: 12 }}>{text}</code>
          {isSensitive(text) && (
            <Tag color="red" style={{ fontSize: 11 }}>Sensitive</Tag>
          )}
        </Space>
      ),
    },
    {
      title: 'Value',
      dataIndex: 'value',
      key: 'value',
      width: '50%',
      render: (text: string, record: EnvVariable) => {
        const isVisible = visibleVars.has(record.name);
        const shouldMask = record.masked === true && !isVisible;
        const displayValue = maskValue(text, shouldMask);
        return (
          <Space>
            <code style={{ fontSize: 12, wordBreak: 'break-all' }}>{displayValue}</code>
            {record.masked && (
              <Tooltip title={isVisible ? 'Hide' : 'Show'}>
                <Button
                  type="text"
                  size="small"
                  icon={isVisible ? <EyeInvisibleOutlined /> : <EyeOutlined />}
                  onClick={() => toggleVisibility(record.name)}
                />
              </Tooltip>
            )}
          </Space>
        );
      },
    },
    {
      title: 'Actions',
      key: 'actions',
      width: '20%',
      render: (_: any, record: EnvVariable) => (
        <Space>
          <Button
            type="primary"
            size="small"
            icon={<EditOutlined />}
            onClick={() => handleEdit(record)}
          >
            Edit
          </Button>
          <Button
            danger
            size="small"
            icon={<DeleteOutlined />}
            onClick={() => handleDelete(record.name)}
          >
            Delete
          </Button>
        </Space>
      ),
    },
  ];

  if (loading) {
    return <Spin />;
  }

  if (error) {
    return <Empty description={`Error: ${error}`} />;
  }

  return (
    <div>
      <Alert
        message="Environment Variables"
        description="View and edit environment variables for this project. Sensitive variables are automatically masked."
        type="info"
        style={{ marginBottom: 16 }}
        showIcon
      />

      <Card
        title="Environment Variables"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={fetchEnvVars}>
              Refresh
            </Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => {
                setEditingVar(null);
                form.resetFields();
                setIsModalVisible(true);
              }}
            >
              Add Variable
            </Button>
          </Space>
        }
        style={{ marginBottom: 16 }}
      >
        {envVars.length === 0 ? (
          <Empty description="No environment variables" />
        ) : (
          <Table
            columns={columns}
            dataSource={envVars}
            rowKey="name"
            pagination={{ pageSize: 20 }}
            size="small"
          />
        )}
      </Card>

      <Divider />

      <Card
        title="About .env Files"
        size="small"
      >
        <div style={{ marginBottom: 16 }}>
          {envFileInfo && (
            <div style={{ marginBottom: 12, padding: 12, border: '1px solid var(--ant-color-border)', borderRadius: 4 }}>
              <div style={{ fontSize: 12, marginBottom: 4 }}>
                <strong>Active .env file:</strong>
                <div style={{ fontFamily: 'monospace', fontSize: 11, marginTop: 4 }}>
                  {envFileInfo.path}
                </div>
              </div>
              <div style={{ fontSize: 12 }}>
                <Space size="small" wrap>
                  {envFileInfo.exists && <Tag color="green">✓ Exists</Tag>}
                  {!envFileInfo.exists && <Tag color="red">✗ Not found</Tag>}
                  {envFileInfo.is_readable && <Tag color="blue">✓ Readable</Tag>}
                  {!envFileInfo.is_readable && <Tag color="orange">⚠ Not readable</Tag>}
                  {envFileInfo.is_writable && <Tag color="blue">✓ Writable</Tag>}
                  {!envFileInfo.is_writable && <Tag color="orange">⚠ Not writable</Tag>}
                </Space>
              </div>
            </div>
          )}
        </div>

        <ul>
          <li><strong>Search order:</strong>
            <ol>
              <li>{project.path}/docker/.env (primary)</li>
              <li>{project.path}/.env (fallback)</li>
            </ol>
          </li>
          <li><strong>Auto-detection:</strong> Keys containing PASSWORD, SECRET, TOKEN, KEY, API_KEY, PRIVATE_KEY, or AUTH are automatically masked</li>
          <li><strong>Editing:</strong> Changes are saved to the active .env file</li>
          <li><strong>Security:</strong> Sensitive values are masked by default - click the eye icon to reveal</li>
        </ul>
      </Card>

      <Modal
        title={editingVar ? `Edit: ${editingVar.name}` : 'Add New Variable'}
        open={isModalVisible}
        onOk={() => form.submit()}
        onCancel={() => {
          setIsModalVisible(false);
          form.resetFields();
          setEditingVar(null);
        }}
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={handleSave}
        >
          <Form.Item
            name="name"
            label="Variable Name"
            rules={[
              { required: true, message: 'Please enter variable name' },
              { pattern: /^[A-Z_][A-Z0-9_]*$/, message: 'Invalid format. Use UPPERCASE_WITH_UNDERSCORES' },
            ]}
          >
            <Input placeholder="MY_VARIABLE" disabled={!!editingVar} />
          </Form.Item>

          <Form.Item
            name="value"
            label="Value"
            rules={[{ required: true, message: 'Please enter value' }]}
          >
            <Input.TextArea
              placeholder="Enter variable value"
              rows={4}
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
};
