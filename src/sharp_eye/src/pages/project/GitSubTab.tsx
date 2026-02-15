import React, { useEffect, useState } from 'react';
import { Card, Table, Tag, Space, Button, Spin, Empty, Descriptions, Timeline, message, Alert } from 'antd';
import { BranchesOutlined, ReloadOutlined, CloudOutlined, SyncOutlined, DownloadOutlined } from '@ant-design/icons';

interface GitCommit {
  hash: string;
  short_hash: string;
  message: string;
  author: string;
  date: string;
}

interface FileChange {
  path: string;
  status: string;
  additions: number;
  deletions: number;
  binary: boolean;
}

interface GitInfoData {
  success: boolean;
  current_branch: string;
  recent_commits: GitCommit[];
  file_changes: FileChange[];
  remote_url?: string;
  has_remote: boolean;
  error?: string;
}

interface Submodule {
  path: string;
  status: 'clean' | 'modified' | 'uninitialized' | 'unknown';
  commit: string;
  branch: string;
}

interface GitSubTabProps {
  onFileChangesUpdate?: (changes: FileChange[]) => void;
}

export const GitSubTab: React.FC<GitSubTabProps> = ({ onFileChangesUpdate }) => {
  const [gitInfo, setGitInfo] = useState<GitInfoData | null>(null);
  const [submodules, setSubmodules] = useState<Submodule[]>([]);
  const [loading, setLoading] = useState(false);
  const [submoduleLoading, setSubmoduleLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchGitInfo = async () => {
    try {
      setLoading(true);
      setError(null);

      const response = await fetch('/api/git/info');

      if (!response.ok) {
        throw new Error(`HTTP error: ${response.status}`);
      }

      const data: GitInfoData = await response.json();

      if (data.error) {
        setError(data.error);
        setGitInfo(null);
      } else {
        setGitInfo(data);
        if (onFileChangesUpdate) {
          onFileChangesUpdate(data.file_changes);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unknown error');
      setGitInfo(null);
    } finally {
      setLoading(false);
    }
  };

  const fetchSubmodules = async () => {
    try {
      setSubmoduleLoading(true);
      const response = await fetch('/api/git/submodules');
      const data = await response.json();

      if (data.submodules) {
        setSubmodules(data.submodules);
      }
    } catch (err) {
      console.error('Failed to fetch submodules:', err);
    } finally {
      setSubmoduleLoading(false);
    }
  };

  const handleInitSubmodules = async () => {
    try {
      setSubmoduleLoading(true);
      const response = await fetch('/api/git/submodules/init', { method: 'POST' });
      const data = await response.json();

      if (data.success) {
        message.success('Submodules initialized');
        fetchSubmodules();
      } else {
        message.error(data.error || 'Failed to initialize submodules');
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Failed to initialize submodules');
    } finally {
      setSubmoduleLoading(false);
    }
  };

  const handleUpdateSubmodules = async () => {
    try {
      setSubmoduleLoading(true);
      const response = await fetch('/api/git/submodules/update', { method: 'POST' });
      const data = await response.json();

      if (data.success) {
        message.success('Submodules updated');
        fetchSubmodules();
      } else {
        message.error(data.error || 'Failed to update submodules');
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : 'Failed to update submodules');
    } finally {
      setSubmoduleLoading(false);
    }
  };

  useEffect(() => {
    fetchGitInfo();
    fetchSubmodules();
    // Auto-refresh every 10 seconds
    const interval = setInterval(fetchGitInfo, 10000);
    return () => clearInterval(interval);
  }, []);

  const getStatusColor = (status: string) => {
    const colors: Record<string, string> = {
      'modified': 'orange',
      'added': 'green',
      'deleted': 'red',
      'renamed': 'blue',
    };
    return colors[status.toLowerCase()] || 'default';
  };

  if (loading && !gitInfo) {
    return <Spin />;
  }

  if (error) {
    return <Empty description={`Error: ${error}`} />;
  }

  if (!gitInfo) {
    return <Empty description="No git information available" />;
  }

  return (
    <div>
      <Card
        title={<Space><BranchesOutlined />Git Repository</Space>}
        extra={
          <Button
            icon={<ReloadOutlined />}
            onClick={() => fetchGitInfo()}
            loading={loading}
          >
            Refresh
          </Button>
        }
        style={{ marginBottom: 16 }}
      >
        <Descriptions column={{ xxl: 3, xl: 2, lg: 2, md: 1 }} size="small">
          <Descriptions.Item label="Current Branch">
            <Tag color="blue" style={{ fontFamily: 'monospace' }}>{gitInfo.current_branch}</Tag>
          </Descriptions.Item>
          <Descriptions.Item label="Remote">
            {gitInfo.has_remote ? (
              <Space>
                <CloudOutlined />
                <code style={{ fontSize: 11 }}>{gitInfo.remote_url}</code>
              </Space>
            ) : (
              <span style={{ color: '#888' }}>No remote configured</span>
            )}
          </Descriptions.Item>
          <Descriptions.Item label="File Changes">
            <Tag color={gitInfo.file_changes.length > 0 ? 'orange' : 'default'}>
              {gitInfo.file_changes.length}
            </Tag>
          </Descriptions.Item>
        </Descriptions>
      </Card>

      {gitInfo.file_changes.length > 0 && (
        <Card
          title="Modified Files"
          style={{ marginBottom: 16 }}
          size="small"
        >
          <Table<FileChange>
            dataSource={gitInfo.file_changes}
            columns={[
              {
                title: 'Status',
                dataIndex: 'status',
                key: 'status',
                width: 100,
                render: (status: string) => (
                  <Tag color={getStatusColor(status)}>{status}</Tag>
                ),
              },
              {
                title: 'File',
                dataIndex: 'path',
                key: 'path',
                render: (path: string) => <code style={{ fontSize: 11 }}>{path}</code>,
              },
              {
                title: 'Changes',
                key: 'changes',
                width: 150,
                render: (_: any, record: FileChange) => (
                  record.binary ? (
                    <Tag>binary</Tag>
                  ) : (
                    <Space>
                      <Tag color="green">+{record.additions}</Tag>
                      <Tag color="red">-{record.deletions}</Tag>
                    </Space>
                  )
                ),
              },
            ]}
            pagination={false}
            size="small"
            rowKey="path"
          />
        </Card>
      )}

      <Card title="Recent Commits" size="small" style={{ marginBottom: 16 }}>
        {gitInfo.recent_commits.length === 0 ? (
          <Empty description="No commits yet" />
        ) : (
          <Timeline
            items={gitInfo.recent_commits.slice(0, 10).map((commit) => ({
              children: (
                <div>
                  <div>
                    <code style={{ fontSize: 10, marginRight: 8 }}>{commit.short_hash}</code>
                    <span style={{ fontSize: 12 }}>{commit.message}</span>
                  </div>
                  <div style={{ fontSize: 11, color: '#888', marginTop: 4 }}>
                    {commit.author} • {new Date(commit.date).toLocaleString()}
                  </div>
                </div>
              ),
            }))}
          />
        )}
      </Card>

      <Card
        title={<Space><SyncOutlined />Git Submodules</Space>}
        extra={
          <Space>
            <Button
              size="small"
              icon={<DownloadOutlined />}
              onClick={handleInitSubmodules}
              loading={submoduleLoading}
            >
              Init
            </Button>
            <Button
              size="small"
              icon={<SyncOutlined />}
              onClick={handleUpdateSubmodules}
              loading={submoduleLoading}
            >
              Update
            </Button>
          </Space>
        }
      >
        {submodules.length === 0 ? (
          <Empty description="No submodules found" />
        ) : (
          <Table<Submodule>
            dataSource={submodules}
            columns={[
              {
                title: 'Status',
                dataIndex: 'status',
                key: 'status',
                width: 100,
                render: (status: string) => {
                  const statusColors: Record<string, string> = {
                    'clean': 'green',
                    'modified': 'orange',
                    'uninitialized': 'red',
                    'unknown': 'default',
                  };
                  return <Tag color={statusColors[status] || 'default'}>{status}</Tag>;
                },
              },
              {
                title: 'Path',
                dataIndex: 'path',
                key: 'path',
                render: (path: string) => <code style={{ fontSize: 11 }}>{path}</code>,
              },
              {
                title: 'Commit',
                dataIndex: 'commit',
                key: 'commit',
                width: 80,
                render: (commit: string) => <code style={{ fontSize: 10 }}>{commit}</code>,
              },
              {
                title: 'Branch',
                dataIndex: 'branch',
                key: 'branch',
                width: 120,
                render: (branch: string) => <Tag>{branch}</Tag>,
              },
            ]}
            pagination={false}
            size="small"
            rowKey="path"
          />
        )}
      </Card>
    </div>
  );
};
