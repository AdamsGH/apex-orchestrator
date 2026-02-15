import React, { useState } from 'react';
import { Card, Form, Input, Button, Checkbox, Space, message, Tabs, Empty, Alert, Tag } from 'antd';
import { BranchesOutlined, CloudOutlined, LinkOutlined } from '@ant-design/icons';

interface FileChange {
  path: string;
  status: string;
  additions: number;
  deletions: number;
}

interface PRCommitSubTabProps {
  fileChanges?: FileChange[];
}

export const PRCommitSubTab: React.FC<PRCommitSubTabProps> = ({ fileChanges = [] }) => {
  const [commitForm] = Form.useForm();
  const [prForm] = Form.useForm();
  const [selectedFiles, setSelectedFiles] = useState<string[]>([]);
  const [prUrl, setPrUrl] = useState<string | null>(null);
  const [lastCommitMessage, setLastCommitMessage] = useState<string>('');
  const [commitLoading, setCommitLoading] = useState(false);
  const [prLoading, setPrLoading] = useState(false);

  const handleCommit = async () => {
    try {
      const values = await commitForm.validateFields();

      if (selectedFiles.length === 0) {
        message.error('Please select at least one file to commit');
        return;
      }

      setCommitLoading(true);

      const response = await fetch('/api/git/commit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: values.message,
          files: selectedFiles,
        }),
      });

      const data = await response.json();

      if (data.success) {
        message.success(`Commit created: ${data.short_hash}`);
        setLastCommitMessage(values.message);
        commitForm.resetFields();
        setSelectedFiles([]);
      } else {
        message.error(data.error || 'Failed to create commit');
      }
    } catch (err) {
      message.error('Error creating commit');
      console.error(err);
    } finally {
      setCommitLoading(false);
    }
  };

  const handleCreatePR = async () => {
    try {
      const values = await prForm.validateFields();

      setPrLoading(true);

      const response = await fetch('/api/git/pull-request', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title: values.title,
          description: values.description || '',
          base_branch: values.baseBranch || 'main',
        }),
      });

      const data = await response.json();

      if (data.success) {
        message.success('Pull request created');
        setPrUrl(data.pr_url);
        prForm.resetFields();
      } else {
        message.error(data.error || 'Failed to create PR');
      }
    } catch (err) {
      message.error('Error creating PR');
      console.error(err);
    } finally {
      setPrLoading(false);
    }
  };

  const getStatusColor = (status: string) => {
    const colors: Record<string, string> = {
      'modified': 'orange',
      'added': 'green',
      'deleted': 'red',
      'renamed': 'blue',
    };
    return colors[status.toLowerCase()] || 'default';
  };

  return (
    <Tabs
      items={[
        {
          key: 'commit',
          label: <Space><BranchesOutlined />Commit</Space>,
          children: (
            <div>
              <Card title="Create Local Commit" style={{ marginBottom: 16 }}>
                {fileChanges.length === 0 ? (
                  <Empty description="No changed files to commit" />
                ) : (
                  <Form form={commitForm} layout="vertical">
                    <Card size="small" title="Select Files" style={{ marginBottom: 16 }}>
                      <Checkbox.Group
                        value={selectedFiles}
                        onChange={(values) => setSelectedFiles(values as string[])}
                        style={{ width: '100%' }}
                      >
                        <Space direction="vertical" style={{ width: '100%' }}>
                          {fileChanges.map(fc => (
                            <Checkbox key={fc.path} value={fc.path}>
                              <Space>
                                <Tag color={getStatusColor(fc.status)}>
                                  {fc.status}
                                </Tag>
                                <code>{fc.path}</code>
                              </Space>
                            </Checkbox>
                          ))}
                        </Space>
                      </Checkbox.Group>
                    </Card>

                    <Form.Item
                      label="Commit Message"
                      name="message"
                      rules={[{ required: true, message: 'Please enter commit message' }]}
                    >
                      <Input.TextArea
                        rows={4}
                        placeholder="Enter commit message..."
                      />
                    </Form.Item>

                    <Form.Item>
                      <Button
                        type="primary"
                        icon={<BranchesOutlined />}
                        onClick={handleCommit}
                        loading={commitLoading}
                      >
                        Create Commit
                      </Button>
                    </Form.Item>
                  </Form>
                )}
              </Card>
            </div>
          ),
        },
        {
          key: 'pr',
          label: <Space><CloudOutlined />Pull Request</Space>,
          children: (
            <div>
              <Card title="Create Pull Request">
                {prUrl && (
                  <Alert
                    message="Pull Request Created Successfully"
                    description={
                      <a href={prUrl} target="_blank" rel="noopener noreferrer">
                        View PR <LinkOutlined />
                      </a>
                    }
                    type="success"
                    showIcon
                    closable
                    onClose={() => setPrUrl(null)}
                    style={{ marginBottom: 16 }}
                  />
                )}

                <Form form={prForm} layout="vertical">
                  <Form.Item
                    label="Title"
                    name="title"
                    rules={[{ required: true, message: 'Please enter PR title' }]}
                    initialValue={lastCommitMessage.split('\n')[0] || ''}
                  >
                    <Input placeholder="Enter PR title" />
                  </Form.Item>

                  <Form.Item
                    label="Description"
                    name="description"
                  >
                    <Input.TextArea
                      rows={6}
                      placeholder="Enter PR description"
                    />
                  </Form.Item>

                  <Form.Item
                    label="Base Branch"
                    name="baseBranch"
                    initialValue="main"
                  >
                    <Input placeholder="main" />
                  </Form.Item>

                  <Form.Item>
                    <Space>
                      <Button
                        type="primary"
                        icon={<CloudOutlined />}
                        onClick={handleCreatePR}
                        loading={prLoading}
                      >
                        Create Pull Request
                      </Button>
                      {!prUrl && (
                        <Alert
                          message="Requires GITHUB_TOKEN environment variable"
                          type="info"
                          showIcon
                        />
                      )}
                    </Space>
                  </Form.Item>
                </Form>
              </Card>
            </div>
          ),
        },
      ]}
    />
  );
};
