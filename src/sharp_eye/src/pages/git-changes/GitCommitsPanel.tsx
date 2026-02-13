import { useCustom } from "@refinedev/core";
import { Table, Tag, Space, Typography } from "antd";
import { ClockCircleOutlined, UserOutlined } from "@ant-design/icons";

const { Text } = Typography;

interface GitCommit {
  hash: string;
  short_hash: string;
  message: string;
  author: string;
  date: string;
  files_changed: number;
  insertions: number;
  deletions: number;
}

interface Props {
  currentBranch?: string;
}

export const GitCommitsPanel: React.FC<Props> = ({ currentBranch }) => {
  const { data, isLoading } = useCustom<GitCommit[]>({
    url: "/api/git/commits",
    method: "get",
    query: {
      limit: 50,
      branch: currentBranch,
    },
  });

  const commits = (data?.data || []) as GitCommit[];

  const columns = [
    {
      title: "Commit",
      dataIndex: "short_hash",
      key: "short_hash",
      width: 100,
      render: (hash: string) => (
        <Text code copyable>
          {hash}
        </Text>
      ),
    },
    {
      title: "Message",
      dataIndex: "message",
      key: "message",
      ellipsis: true,
    },
    {
      title: "Author",
      dataIndex: "author",
      key: "author",
      width: 150,
      render: (author: string) => (
        <Space>
          <UserOutlined />
          {author}
        </Space>
      ),
    },
    {
      title: "Date",
      dataIndex: "date",
      key: "date",
      width: 180,
      render: (date: string) => {
        try {
          return (
            <Space>
              <ClockCircleOutlined />
              {new Date(date).toLocaleString()}
            </Space>
          );
        } catch {
          return date;
        }
      },
    },
    {
      title: "Changes",
      key: "changes",
      width: 180,
      render: (_: any, record: GitCommit) => (
        <Space>
          <Tag>{record.files_changed} files</Tag>
          <Tag color="green">+{record.insertions}</Tag>
          <Tag color="red">-{record.deletions}</Tag>
        </Space>
      ),
    },
  ];

  return (
    <Table
      dataSource={commits}
      columns={columns}
      rowKey="hash"
      loading={isLoading}
      pagination={{ pageSize: 25 }}
      size="small"
    />
  );
};
