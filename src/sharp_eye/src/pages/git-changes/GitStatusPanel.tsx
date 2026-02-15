import { useState } from "react";
import { useCustomMutation } from "@refinedev/core";
import { Table, Tag, Space, Button, Drawer, Typography, Empty, Popconfirm, App } from "antd";
import { FileOutlined, EyeOutlined, UndoOutlined, SaveOutlined, InboxOutlined } from "@ant-design/icons";
import { GitDiffViewer } from "./GitDiffViewer";

const { Text } = Typography;

interface GitFileChange {
  path: string;
  status: string;
  additions: number;
  deletions: number;
  binary: boolean;
  old_path?: string;
}

interface Props {
  status?: {
    changed_files: GitFileChange[];
  };
  isLoading: boolean;
}

export const GitStatusPanel: React.FC<Props> = ({ status, isLoading }) => {
  const { message } = App.useApp();
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [diffDrawerOpen, setDiffDrawerOpen] = useState(false);
  const { mutate: revertFile, isLoading: isReverting } = useCustomMutation();
  const { mutate: stashFile, isLoading: isStashing } = useCustomMutation();

  const handleViewDiff = (filePath: string) => {
    setSelectedFile(filePath);
    setDiffDrawerOpen(true);
  };

  const handleRevertFile = (filePath: string) => {
    revertFile(
      {
        url: "/api/git/revert-file",
        method: "post",
        values: { file_path: filePath },
      },
      {
        onSuccess: () => {
          message.success(`File reverted successfully: ${filePath}`);
          // Trigger git status refresh
          window.dispatchEvent(new Event("git-status-changed"));
        },
        onError: (error: any) => {
          message.error(error?.message || "Failed to revert file");
        },
      }
    );
  };

  // Filter files to exclude apex/ submodule
  const getNonApexFiles = (files: GitFileChange[]) => {
    return files.filter(f => !f.path.startsWith("apex/"));
  };

  const handleStashFile = (filePath: string) => {
    stashFile(
      {
        url: `/api/git/stash/push?message=${encodeURIComponent(`Stash: ${filePath}`)}`,
        method: "post",
        values: {},
      },
      {
        onSuccess: () => {
          message.success(`Stashed: ${filePath}`);
          window.dispatchEvent(new Event("git-status-changed"));
        },
        onError: (error: any) => {
          const errorMsg =
            error?.response?.data?.detail ||
            error?.detail ||
            error?.message ||
            "Failed to stash file";
          message.error(errorMsg);
        },
      }
    );
  };

  const handleStashAll = () => {
    const nonApexFiles = getNonApexFiles(status?.changed_files || []);
    if (nonApexFiles.length === 0) return;

    const fileCount = nonApexFiles.length;
    stashFile(
      {
        url: `/api/git/stash/push?message=${encodeURIComponent(`Stash: ${fileCount} files`)}`,
        method: "post",
        values: {},
      },
      {
        onSuccess: () => {
          message.success(`Stashed ${fileCount} files successfully`);
          window.dispatchEvent(new Event("git-status-changed"));
        },
        onError: (error: any) => {
          const errorMsg =
            error?.response?.data?.detail ||
            error?.detail ||
            error?.message ||
            "Failed to stash files";
          message.error(errorMsg);
        },
      }
    );
  };

  const isApexFile = (filePath: string) => filePath.startsWith("apex/");
  const nonApexFiles = getNonApexFiles(status?.changed_files || []);
  const hasNonApexChanges = nonApexFiles.length > 0;

  const columns = [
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
    {
      title: "Actions",
      key: "actions",
      width: 240,
      render: (_: any, record: GitFileChange) => (
        <Space>
          <Button
            size="small"
            icon={<EyeOutlined />}
            onClick={() => handleViewDiff(record.path)}
            disabled={record.binary}
          >
            Diff
          </Button>
          <Button
            size="small"
            icon={<SaveOutlined />}
            onClick={() => handleStashFile(record.path)}
            disabled={isApexFile(record.path)}
            title={isApexFile(record.path) ? "Cannot stash submodule files" : "Stash this file temporarily"}
          >
            Stash
          </Button>
          <Popconfirm
            title="Revert file changes?"
            description={`This will discard all changes to "${record.path}" and restore it from HEAD. This cannot be undone.`}
            onConfirm={() => handleRevertFile(record.path)}
            okText="Revert"
            cancelText="Cancel"
            okButtonProps={{ danger: true }}
          >
            <Button
              size="small"
              danger
              icon={<UndoOutlined />}
              loading={isReverting}
            >
              Revert
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <>
      <Space style={{ marginBottom: 16, width: "100%" }} direction="vertical" size="middle">
        <Button
          type="primary"
          icon={<InboxOutlined />}
          onClick={handleStashAll}
          disabled={!hasNonApexChanges}
          loading={isStashing}
          title={!hasNonApexChanges ? "All changes are in submodule (apex/)" : undefined}
        >
          Stash All Changes
        </Button>
        <Table
          dataSource={status?.changed_files || []}
          columns={columns}
          rowKey="path"
          loading={isLoading}
          pagination={false}
          size="small"
          locale={{
            emptyText: <Empty description="No changes detected" />,
          }}
        />
      </Space>

      <Drawer
        title={`Diff: ${selectedFile}`}
        placement="right"
        width="60%"
        open={diffDrawerOpen}
        onClose={() => setDiffDrawerOpen(false)}
      >
        {selectedFile && <GitDiffViewer filePath={selectedFile} />}
      </Drawer>
    </>
  );
};
