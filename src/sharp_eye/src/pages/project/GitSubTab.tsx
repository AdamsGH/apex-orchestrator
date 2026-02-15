import React, { useEffect, useState } from 'react';
import { Card, Table, Tag, Space, Button, Spin, Empty, Descriptions, Timeline } from 'antd';
import { BranchesOutlined, ReloadOutlined, CloudOutlined } from '@ant-design/icons';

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

interface GitSubTabProps {
  onFileChangesUpdate?: (changes: FileChange[]) => void;
}

export const GitSubTab: React.FC<GitSubTabProps> = ({ onFileChangesUpdate }) => {
  const [gitInfo, setGitInfo] = useState<GitInfoData | null>(null);
  const [loading, setLoading] = useState(false);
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

  useEffect(() => {
    fetchGitInfo();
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

      <Card title="Recent Commits" size="small">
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
    </div>
  );
};
