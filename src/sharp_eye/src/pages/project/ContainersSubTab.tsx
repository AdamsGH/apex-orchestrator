import React, { useEffect, useState, useRef } from 'react';
import {
  Card, Tabs, Table, Tag, Space, Button, Spin, Empty, Descriptions,
  Tooltip, message, InputNumber, Switch, Drawer, Typography, Collapse
} from 'antd';
import {
  DockerOutlined, ReloadOutlined, CodeOutlined, PlayCircleOutlined,
  PauseCircleOutlined, ReloadOutlined as RestartIcon, StopOutlined,
  VerticalAlignTopOutlined, VerticalAlignBottomOutlined, CheckCircleOutlined,
  CloseCircleOutlined
} from '@ant-design/icons';
import { ProjectConfig } from '../../config/projects';
import { colorizeLogText } from '../logs/ColoredLogLine';

const { Title, Text } = Typography;

interface Service {
  name: string;
  image: string;
  ports: string[];
  environment: Record<string, string>;
  profile: string;
}

interface ContainerStatus {
  name: string;
  container_name: string;
  image: string;
  state: string;
  running: boolean;
  uptime_seconds?: number;
  memory_bytes?: number;
  memory_percent?: number;
  cpu_percent?: number;
  ports: string[];
  environment: Record<string, string>;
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

const formatBytes = (bytes: number | undefined): string => {
  if (!bytes) return 'N/A';
  const mb = bytes / 1024 / 1024;
  if (mb > 1024) return (mb / 1024).toFixed(2) + ' GB';
  return mb.toFixed(2) + ' MB';
};

const formatUptime = (seconds: number | undefined): string => {
  if (!seconds) return 'N/A';
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return `${h}h ${m}m ${s}s`;
};

export const ContainersSubTab: React.FC<ContainersSubTabProps> = ({ project }) => {
  const [selectedProfile, setSelectedProfile] = useState<string>('all');
  const [services, setServices] = useState<Service[]>([]);
  const [containerStatuses, setContainerStatuses] = useState<Record<string, ContainerStatus>>({});
  const [containerEnv, setContainerEnv] = useState<Record<string, Record<string, string>>>({});
  const [containerEnvLoading, setContainerEnvLoading] = useState<Record<string, boolean>>({});
  const [dockerData, setDockerData] = useState<DockerComposeData | null>(null);
  const [loading, setLoading] = useState(false);
  const [statusLoading, setStatusLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedContainer, setSelectedContainer] = useState<string | null>(null);
  const [logsDrawerVisible, setLogsDrawerVisible] = useState(false);
  const [containerLogs, setContainerLogs] = useState<string>('');
  const [logsLoading, setLogsLoading] = useState(false);
  const [tailLines, setTailLines] = useState(200);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const logsContainerRef = useRef<HTMLPreElement>(null);
  const autoRefreshIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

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

  const fetchContainerStatuses = async () => {
    if (!project.dockerComposePath) {
      return;
    }

    try {
      setStatusLoading(true);

      const response = await fetch(
        `/api/docker/containers/status?docker_compose_path=${encodeURIComponent(project.dockerComposePath)}`
      );

      if (!response.ok) {
        const errorText = await response.text();
        throw new Error(`HTTP error: ${response.status} - ${errorText}`);
      }

      const data: Record<string, ContainerStatus> = await response.json();
      setContainerStatuses(data);
    } catch (err) {
      message.error(`Failed to fetch container status: ${err instanceof Error ? err.message : 'Unknown error'}`);
    } finally {
      setStatusLoading(false);
    }
  };

  const fetchContainerLogs = async (serviceName: string) => {
    try {
      setLogsLoading(true);
      const status = containerStatuses[serviceName];
      if (!status) {
        setContainerLogs('Container status not available');
        return;
      }

      const response = await fetch(
        `/api/logs/container/${status.container_name}?tail=${tailLines}`
      );

      if (!response.ok) {
        throw new Error(`HTTP error: ${response.status}`);
      }

      const data = await response.json();
      setContainerLogs(data.logs || 'No logs available');

      // Auto-scroll to bottom
      if (logsContainerRef.current) {
        setTimeout(() => {
          if (logsContainerRef.current) {
            logsContainerRef.current.scrollTop = logsContainerRef.current.scrollHeight;
          }
        }, 0);
      }
    } catch (err) {
      setContainerLogs(`Error: ${err instanceof Error ? err.message : 'Unknown error'}`);
    } finally {
      setLogsLoading(false);
    }
  };

  const manageContainer = async (serviceName: string, action: string) => {
    const status = containerStatuses[serviceName];
    if (!status) return;

    try {
      const response = await fetch(`/api/docker/containers/${status.container_name}/${action}`, {
        method: 'POST',
      });

      if (!response.ok) {
        throw new Error(`HTTP error: ${response.status}`);
      }

      const result = await response.json();
      if (result.success) {
        message.success(result.message);
        await fetchContainerStatuses();
      } else {
        message.error(result.message);
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Unknown error');
    }
  };

  const fetchContainerEnv = async (serviceName: string) => {
    const status = containerStatuses[serviceName];
    if (!status || containerEnv[serviceName]) return;

    try {
      setContainerEnvLoading(prev => ({ ...prev, [serviceName]: true }));
      const response = await fetch(`/api/docker/containers/${status.container_name}/env`);

      if (!response.ok) {
        throw new Error(`HTTP error: ${response.status}`);
      }

      const data: Record<string, string> = await response.json();
      setContainerEnv(prev => ({ ...prev, [serviceName]: data }));
    } catch (err) {
      message.error(`Failed to fetch container env: ${err instanceof Error ? err.message : 'Unknown error'}`);
    } finally {
      setContainerEnvLoading(prev => ({ ...prev, [serviceName]: false }));
    }
  };

  const handleShowLogs = async (serviceName: string) => {
    setSelectedContainer(serviceName);
    setLogsDrawerVisible(true);
    await fetchContainerLogs(serviceName);
  };

  const scrollToTop = () => {
    if (logsContainerRef.current) {
      logsContainerRef.current.scrollTop = 0;
    }
  };

  const scrollToBottom = () => {
    if (logsContainerRef.current) {
      logsContainerRef.current.scrollTop = logsContainerRef.current.scrollHeight;
    }
  };

  useEffect(() => {
    fetchDockerData();
    fetchContainerStatuses();
  }, [selectedProfile, project.name]);

  // Fetch container environment variables for running services when they become available
  useEffect(() => {
    Object.entries(containerStatuses).forEach(([serviceName, status]) => {
      if (status.running && !containerEnv[serviceName] && !containerEnvLoading[serviceName]) {
        fetchContainerEnv(serviceName);
      }
    });
  }, [Object.keys(containerStatuses).length]);

  // Auto-refresh logs
  useEffect(() => {
    if (autoRefresh && selectedContainer && logsDrawerVisible) {
      autoRefreshIntervalRef.current = setInterval(() => {
        fetchContainerLogs(selectedContainer);
      }, 3000);
    } else if (autoRefreshIntervalRef.current) {
      clearInterval(autoRefreshIntervalRef.current);
    }

    return () => {
      if (autoRefreshIntervalRef.current) {
        clearInterval(autoRefreshIntervalRef.current);
      }
    };
  }, [autoRefresh, selectedContainer, logsDrawerVisible]);

  if (error && !project.dockerComposePath) {
    return <Empty description="No docker-compose.yml configured for this project" />;
  }

  const profiles = dockerData?.profiles || [];
  const filteredServices = selectedProfile === 'all'
    ? services
    : services.filter(s => s.profile === selectedProfile);

  const columns = [
    {
      title: 'Service',
      dataIndex: 'name',
      key: 'name',
      width: '15%',
      render: (text: string) => <strong>{text}</strong>,
    },
    {
      title: 'Status',
      key: 'status',
      width: '12%',
      render: (_: any, record: Service) => {
        const status = containerStatuses[record.name];
        if (!status) return <Spin size="small" />;
        return (
          <Space>
            {status.running ? (
              <CheckCircleOutlined style={{ color: '#52c41a' }} />
            ) : (
              <CloseCircleOutlined style={{ color: '#ff4d4f' }} />
            )}
            <Tag color={status.running ? 'success' : 'default'}>
              {status.state}
            </Tag>
          </Space>
        );
      },
    },
    {
      title: 'Image',
      dataIndex: 'image',
      key: 'image',
      width: '20%',
      render: (text: string) => <code style={{ fontSize: 11 }}>{text}</code>,
    },
    {
      title: 'Memory',
      key: 'memory',
      width: '10%',
      render: (_: any, record: Service) => {
        const status = containerStatuses[record.name];
        return status ? (
          <Tooltip title={`${status.memory_percent?.toFixed(1)}% of limit`}>
            {formatBytes(status.memory_bytes)}
          </Tooltip>
        ) : (
          'N/A'
        );
      },
    },
    {
      title: 'Uptime',
      key: 'uptime',
      width: '12%',
      render: (_: any, record: Service) => {
        const status = containerStatuses[record.name];
        return status ? formatUptime(status.uptime_seconds) : 'N/A';
      },
    },
    {
      title: 'Ports',
      dataIndex: 'ports',
      key: 'ports',
      width: '15%',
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
      title: 'Actions',
      key: 'actions',
      width: '16%',
      render: (_: any, record: Service) => {
        const status = containerStatuses[record.name];
        if (!status) return <Spin size="small" />;

        return (
          <Space size="small">
            <Tooltip title="View logs">
              <Button
                type="text"
                size="small"
                icon={<CodeOutlined />}
                onClick={() => handleShowLogs(record.name)}
              />
            </Tooltip>

            {status.running ? (
              <>
                <Tooltip title="Pause">
                  <Button
                    type="text"
                    size="small"
                    icon={<PauseCircleOutlined />}
                    onClick={() => manageContainer(record.name, 'pause')}
                  />
                </Tooltip>
                <Tooltip title="Restart">
                  <Button
                    type="text"
                    size="small"
                    icon={<RestartIcon />}
                    onClick={() => manageContainer(record.name, 'restart')}
                  />
                </Tooltip>
                <Tooltip title="Stop">
                  <Button
                    type="text"
                    size="small"
                    danger
                    icon={<StopOutlined />}
                    onClick={() => manageContainer(record.name, 'stop')}
                  />
                </Tooltip>
              </>
            ) : (
              <Tooltip title="Start">
                <Button
                  type="text"
                  size="small"
                  icon={<PlayCircleOutlined />}
                  onClick={() => manageContainer(record.name, 'start')}
                />
              </Tooltip>
            )}
          </Space>
        );
      },
    },
  ];

  return (
    <div>
      <Card
        title={<Space><DockerOutlined />Docker Compose Services</Space>}
        extra={
          <Button
            icon={<ReloadOutlined />}
            onClick={() => {
              fetchDockerData();
              fetchContainerStatuses();
            }}
            loading={loading || statusLoading}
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

      {statusLoading && <Spin />}

      <Table<Service>
        dataSource={filteredServices}
        columns={columns}
        rowKey="name"
        size="small"
        pagination={false}
        expandable={{
          expandedRowRender: (service) => {
            const status = containerStatuses[service.name];
            const composeEnv = Object.entries(service.environment);
            const containerEnvData = containerEnv[service.name] || {};
            const isLoadingEnv = containerEnvLoading[service.name];

            return (
              <div style={{ marginBottom: 16 }}>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24, marginBottom: 16 }}>
                  <div>
                    <Title level={5}>Container Information</Title>
                    <Descriptions column={1} size="small" bordered>
                      <Descriptions.Item label="Image">
                        <code style={{ fontSize: 12 }}>{service.image}</code>
                      </Descriptions.Item>
                      {status && (
                        <>
                          <Descriptions.Item label="State">
                            <Tag color={status.running ? 'success' : 'default'}>
                              {status.state}
                            </Tag>
                          </Descriptions.Item>
                          {status.memory_percent !== undefined && (
                            <Descriptions.Item label="Memory Usage">
                              <div>
                                <div>{formatBytes(status.memory_bytes)}</div>
                                <div style={{ fontSize: 12, color: 'rgba(255, 255, 255, 0.65)' }}>
                                  {status.memory_percent?.toFixed(1)}% of limit
                                </div>
                              </div>
                            </Descriptions.Item>
                          )}
                          {status.cpu_percent !== undefined && (
                            <Descriptions.Item label="CPU Usage">
                              {status.cpu_percent?.toFixed(2)}%
                            </Descriptions.Item>
                          )}
                          {status.uptime_seconds && (
                            <Descriptions.Item label="Uptime">
                              {formatUptime(status.uptime_seconds)}
                            </Descriptions.Item>
                          )}
                        </>
                      )}
                    </Descriptions>
                  </div>

                  <div>
                    <Title level={5}>Docker Compose Environment</Title>
                    {composeEnv.length > 0 ? (
                      <div style={{ maxHeight: 300, overflowY: 'auto' }}>
                        {composeEnv.map(([key, value]) => (
                          <div
                            key={key}
                            style={{
                              fontSize: 12,
                              marginBottom: 8,
                              padding: 8,
                              backgroundColor: 'rgba(24, 144, 255, 0.08)',
                              borderLeft: '3px solid #1890ff',
                              borderRadius: 4,
                              color: 'inherit'
                            }}
                          >
                            <div style={{ fontWeight: 'bold', color: '#1890ff', marginBottom: 4 }}>{key}</div>
                            <div style={{ wordBreak: 'break-all', color: 'rgba(255, 255, 255, 0.7)', fontSize: 11 }}>
                              {value}
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <Empty description="No environment variables configured" />
                    )}
                  </div>
                </div>

                <Title level={5}>Container Runtime Environment</Title>
                <Collapse
                  items={[
                    {
                      key: 'runtime-env',
                      label: `${Object.keys(containerEnvData).length} environment variables`,
                      children: (
                        <div style={{ display: 'flex', flexDirection: 'column', height: 'auto', minHeight: 300 }}>
                          {isLoadingEnv ? (
                            <Spin size="small" />
                          ) : Object.keys(containerEnvData).length > 0 ? (
                            <Table<[string, string]>
                              dataSource={Object.entries(containerEnvData)}
                              columns={[
                                {
                                  title: 'Variable',
                                  dataIndex: '0',
                                  key: 'key',
                                  width: '30%',
                                  render: (text: string) => (
                                    <code style={{ fontSize: 12, color: '#34d399' }}>{text}</code>
                                  ),
                                },
                                {
                                  title: 'Value',
                                  dataIndex: '1',
                                  key: 'value',
                                  width: '70%',
                                  render: (text: string) => (
                                    <code style={{ fontSize: 12, wordBreak: 'break-all' }}>{text}</code>
                                  ),
                                },
                              ]}
                              rowKey="0"
                              size="small"
                              pagination={false}
                              style={{ flex: 1 }}
                            />
                          ) : (
                            <Empty description="No environment variables found in container" />
                          )}
                        </div>
                      ),
                    },
                  ]}
                  defaultActiveKey={[]}
                  onChange={() => {
                    // Fetch container env when clicked
                    if (!containerEnvData || Object.keys(containerEnvData).length === 0) {
                      fetchContainerEnv(service.name);
                    }
                  }}
                />
              </div>
            );
          },
        }}
      />

      <Drawer
        title={`Container Logs: ${selectedContainer}`}
        placement="bottom"
        onClose={() => setLogsDrawerVisible(false)}
        open={logsDrawerVisible}
        height="70vh"
        styles={{ body: { padding: 0, display: 'flex', flexDirection: 'column' } }}
      >
        <div style={{ padding: 16, borderBottom: '1px solid #f0f0f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <Space>
            <Space>
              <Text>Tail:</Text>
              <InputNumber
                min={50}
                max={10000}
                step={50}
                value={tailLines}
                onChange={(value) => setTailLines(value || 200)}
                style={{ width: 100 }}
              />
            </Space>

            <Space>
              <Text>Auto-refresh:</Text>
              <Switch
                checked={autoRefresh}
                onChange={setAutoRefresh}
                checkedChildren={<PlayCircleOutlined />}
                unCheckedChildren={<PauseCircleOutlined />}
              />
            </Space>

            <Button
              size="small"
              icon={<ReloadOutlined />}
              onClick={() => selectedContainer && fetchContainerLogs(selectedContainer)}
              loading={logsLoading}
            >
              Refresh
            </Button>
          </Space>

          <Space>
            <Button
              size="small"
              icon={<VerticalAlignTopOutlined />}
              onClick={scrollToTop}
              title="Scroll to top"
            />
            <Button
              size="small"
              icon={<VerticalAlignBottomOutlined />}
              onClick={scrollToBottom}
              title="Scroll to bottom"
            />
          </Space>
        </div>

        <pre
          ref={logsContainerRef}
          style={{
            background: '#1a1a1a',
            color: '#f0f0f0',
            padding: 16,
            borderRadius: 0,
            fontSize: 12,
            fontFamily: "'Courier New', monospace",
            overflowX: 'auto',
            overflowY: 'auto',
            flex: 1,
            margin: 0,
            whiteSpace: 'pre-wrap',
            wordWrap: 'break-word',
          }}
        >
          {colorizeLogText(containerLogs)}
        </pre>
      </Drawer>
    </div>
  );
};
