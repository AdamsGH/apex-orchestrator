import { useState } from "react";
import { Table, Tag, Space, Button, Drawer, Typography, Empty } from "antd";
import { FileOutlined, EyeOutlined } from "@ant-design/icons";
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
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [diffDrawerOpen, setDiffDrawerOpen] = useState(false);

  const handleViewDiff = (filePath: string) => {
    setSelectedFile(filePath);
    setDiffDrawerOpen(true);
  };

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
      width: 100,
      render: (_: any, record: GitFileChange) => (
        <Button
          size="small"
          icon={<EyeOutlined />}
          onClick={() => handleViewDiff(record.path)}
          disabled={record.binary}
        >
          Diff
        </Button>
      ),
    },
  ];

  return (
    <>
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
