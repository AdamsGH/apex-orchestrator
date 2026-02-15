import { useState } from "react";
import { useCustom, useCustomMutation } from "@refinedev/core";
import { Table, Tag, Space, Typography, Tooltip, Button, Modal, Popconfirm, App } from "antd";
import {
  CheckCircleOutlined,
  RocketOutlined,
  EyeOutlined,
  DeleteOutlined,
  FileOutlined,
} from "@ant-design/icons";

const { Text } = Typography;

interface GitBranch {
  name: string;
  current: boolean;
  commit_hash: string;
  commit_message: string;
  commit_date: string;
  author: string;
  is_apex_branch: boolean;
}

interface GitFileChange {
  path: string;
  status: string;
  additions: number;
  deletions: number;
  binary: boolean;
}

export const GitBranchesPanel: React.FC = () => {
  const { message, modal } = App.useApp();
  const [selectedBranch, setSelectedBranch] = useState<string | null>(null);
  const [changesModalOpen, setChangesModalOpen] = useState(false);

  const { data, isLoading, refetch } = useCustom<GitBranch[]>({
    url: "/api/git/branches",
    method: "get",
    queryOptions: {
      refetchInterval: 10000, // Refresh every 10 seconds
    },
  });

  const { data: branchChanges, isLoading: changesLoading } = useCustom<GitFileChange[]>({
    url: selectedBranch ? `/api/git/branch-diff?branch=${encodeURIComponent(selectedBranch)}` : "/api/git/branch-diff?branch=",
    method: "get",
    queryOptions: {
      enabled: !!selectedBranch && changesModalOpen,
    },
  });

  const { mutate: deleteBranch } = useCustomMutation();

  const branches = (data?.data || []) as GitBranch[];
  const apexBranches = branches.filter((b) => b.is_apex_branch);

  const handleViewChanges = (branchName: string) => {
    setSelectedBranch(branchName);
    setChangesModalOpen(true);
  };

  const handleDeleteBranch = (branchName: string, force: boolean = false) => {
    deleteBranch(
      {
        url: `/api/git/branches/${branchName}${force ? "?force=true" : ""}`,
        method: "delete",
        values: {},
      },
      {
        onSuccess: (data: any) => {
          // Check if response contains an error detail
          if (data?.detail && data.detail.includes("not fully merged")) {
            modal.confirm({
              title: "Branch not fully merged",
              content: `Branch "${branchName}" has not been merged. Force delete?`,
              okText: "Force Delete",
              cancelText: "Cancel",
              okButtonProps: { danger: true },
              onOk() {
                handleDeleteBranch(branchName, true);
              },
            });
          } else {
            message.success(`Branch "${branchName}" deleted successfully`);
            refetch();
          }
        },
        onError: (error: any) => {
          const errorMsg =
            error?.response?.data?.detail ||
            error?.message ||
            "Failed to delete branch";

          // If it's a merge conflict, offer force delete
          if (errorMsg.includes("not fully merged")) {
            modal.confirm({
              title: "Branch not fully merged",
              content: `Branch "${branchName}" has not been merged. Force delete?`,
              okText: "Force Delete",
              cancelText: "Cancel",
              okButtonProps: { danger: true },
              onOk() {
                handleDeleteBranch(branchName, true);
              },
            });
          } else {
            message.error(errorMsg);
          }
        },
      }
    );
  };

  const columns = [
    {
      title: "Branch",
      dataIndex: "name",
      key: "name",
      render: (name: string, record: GitBranch) => (
        <Space>
          {record.current && (
            <Tooltip title="Current Branch">
              <CheckCircleOutlined style={{ color: "#52c41a" }} />
            </Tooltip>
          )}
          {record.is_apex_branch && (
            <Tooltip title="APEX Generated">
              <RocketOutlined style={{ color: "#1890ff" }} />
            </Tooltip>
          )}
          <Text strong={record.current}>{name}</Text>
        </Space>
      ),
    },
    {
      title: "Last Commit",
      dataIndex: "commit_message",
      key: "commit_message",
      ellipsis: true,
    },
    {
      title: "Author",
      dataIndex: "author",
      key: "author",
      width: 150,
    },
    {
      title: "Date",
      dataIndex: "commit_date",
      key: "commit_date",
      width: 180,
      render: (date: string) => {
        try {
          return new Date(date).toLocaleString();
        } catch {
          return date;
        }
      },
    },
    {
      title: "Commit",
      dataIndex: "commit_hash",
      key: "commit_hash",
      width: 100,
      render: (hash: string) => (
        <Text code copyable>
          {hash}
        </Text>
      ),
    },
    {
      title: "Actions",
      key: "actions",
      width: 180,
      render: (_: any, record: GitBranch) => (
        <Space>
          <Button
            size="small"
            icon={<EyeOutlined />}
            onClick={() => handleViewChanges(record.name)}
          >
            Changes
          </Button>
          {record.is_apex_branch && !record.current && (
            <Popconfirm
              title="Delete branch"
              description={`Are you sure you want to delete "${record.name}"?`}
              onConfirm={() => handleDeleteBranch(record.name)}
              okText="Yes"
              cancelText="No"
              okButtonProps={{ danger: true }}
            >
              <Button
                size="small"
                danger
                icon={<DeleteOutlined />}
              />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  const changesColumns = [
    {
      title: "File",
      dataIndex: "path",
      key: "path",
      render: (path: string) => (
        <Space>
          <FileOutlined />
          <Text code>{path}</Text>
        </Space>
      ),
    },
    {
      title: "Status",
      dataIndex: "status",
      key: "status",
      width: 120,
      render: (status: string) => {
        const colorMap: Record<string, string> = {
          modified: "orange",
          added: "green",
          deleted: "red",
          renamed: "blue",
        };
        return <Tag color={colorMap[status] || "default"}>{status}</Tag>;
      },
    },
    {
      title: "Changes",
      key: "changes",
      width: 150,
      render: (_: any, record: GitFileChange) => {
        if (record.binary) {
          return <Tag color="purple">Binary</Tag>;
        }
        return (
          <Space>
            <Tag color="green">+{record.additions}</Tag>
            <Tag color="red">-{record.deletions}</Tag>
          </Space>
        );
      },
    },
  ];

  // Ensure branchChanges.data is an array
  const changesData = Array.isArray(branchChanges?.data)
    ? branchChanges.data
    : [];

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <Tag color="blue">
          <RocketOutlined /> APEX Branches: {apexBranches.length}
        </Tag>
        <Tag>Total Branches: {branches.length}</Tag>
      </Space>

      <Table
        dataSource={branches}
        columns={columns}
        rowKey="name"
        loading={isLoading}
        pagination={{ pageSize: 20 }}
        size="small"
      />

      <Modal
        title={`Changes in branch: ${selectedBranch}`}
        open={changesModalOpen}
        onCancel={() => {
          setChangesModalOpen(false);
          setSelectedBranch(null);
        }}
        footer={null}
        width="70%"
      >
        <Table
          dataSource={changesData}
          columns={changesColumns}
          rowKey="path"
          loading={changesLoading}
          pagination={false}
          size="small"
          scroll={{ y: 400 }}
        />
      </Modal>
    </div>
  );
};
