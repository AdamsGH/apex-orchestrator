import { useState } from "react";
import { useCustom, useCustomMutation } from "@refinedev/core";
import {
  Button,
  Modal,
  Table,
  Space,
  Tag,
  Popconfirm,
  Input,
  App,
  Typography,
  Tooltip,
} from "antd";
import {
  SaveOutlined,
  DownloadOutlined,
  CheckCircleOutlined,
  DeleteOutlined,
  HistoryOutlined,
} from "@ant-design/icons";

const { Text } = Typography;

interface GitStashEntry {
  index: number;
  name: string;
  message: string;
  branch: string;
  date: string;
}

export const GitStashManager: React.FC = () => {
  const { message } = App.useApp();
  const [modalOpen, setModalOpen] = useState(false);
  const [stashMessage, setStashMessage] = useState("");

  const { data, isLoading, refetch } = useCustom<GitStashEntry[]>({
    url: "/api/git/stash/list",
    method: "get",
    queryOptions: {
      enabled: modalOpen,
      refetchInterval: modalOpen ? 5000 : false,
    },
  });

  const { mutate: createStash, isLoading: isCreating } = useCustomMutation();
  const { mutate: popStash } = useCustomMutation();
  const { mutate: applyStash } = useCustomMutation();
  const { mutate: dropStash } = useCustomMutation();

  const stashes = (Array.isArray(data?.data) ? data.data : []) as GitStashEntry[];

  const handleCreateStash = () => {
    const msg = stashMessage.trim() || "WIP";
    createStash(
      {
        url: `/api/git/stash/push?message=${encodeURIComponent(msg)}`,
        method: "post",
        values: {},
      },
      {
        onSuccess: () => {
          message.success(`Stash created: ${msg}`);
          setStashMessage("");
          refetch();
          // Dispatch event to refresh status
          window.dispatchEvent(new CustomEvent("git-status-changed"));
        },
        onError: (error: any) => {
          const errorMsg =
            error?.response?.data?.detail ||
            error?.detail ||
            error?.message ||
            "Failed to create stash";
          message.error(errorMsg, 10);
        },
      }
    );
  };

  const handlePopStash = (index: number) => {
    popStash(
      {
        url: `/api/git/stash/pop?index=${index}`,
        method: "post",
        values: {},
      },
      {
        onSuccess: () => {
          message.success("Stash popped successfully");
          refetch();
          window.dispatchEvent(new CustomEvent("git-status-changed"));
        },
        onError: (error: any) => {
          const errorMsg =
            error?.response?.data?.detail ||
            error?.detail ||
            error?.message ||
            "Failed to pop stash";
          message.error(errorMsg, 10);
        },
      }
    );
  };

  const handleApplyStash = (index: number) => {
    applyStash(
      {
        url: `/api/git/stash/apply?index=${index}`,
        method: "post",
        values: {},
      },
      {
        onSuccess: () => {
          message.success("Stash applied successfully");
          refetch();
          window.dispatchEvent(new CustomEvent("git-status-changed"));
        },
        onError: (error: any) => {
          const errorMsg =
            error?.response?.data?.detail ||
            error?.detail ||
            error?.message ||
            "Failed to apply stash";
          message.error(errorMsg, 10);
        },
      }
    );
  };

  const handleDropStash = (index: number) => {
    dropStash(
      {
        url: `/api/git/stash/drop?index=${index}`,
        method: "delete",
        values: {},
      },
      {
        onSuccess: () => {
          message.success("Stash dropped successfully");
          refetch();
        },
        onError: (error: any) => {
          const errorMsg =
            error?.response?.data?.detail ||
            error?.detail ||
            error?.message ||
            "Failed to drop stash";
          message.error(errorMsg, 10);
        },
      }
    );
  };

  const columns = [
    {
      title: "Index",
      dataIndex: "index",
      key: "index",
      width: 60,
      render: (index: number) => <Tag color="blue">{index}</Tag>,
    },
    {
      title: "Message",
      dataIndex: "message",
      key: "message",
      ellipsis: true,
    },
    {
      title: "Branch",
      dataIndex: "branch",
      key: "branch",
      width: 150,
      render: (branch: string) => <Text code>{branch}</Text>,
    },
    {
      title: "Date",
      dataIndex: "date",
      key: "date",
      width: 120,
    },
    {
      title: "Actions",
      key: "actions",
      width: 220,
      render: (_: any, record: GitStashEntry) => (
        <Space size="small">
          <Tooltip title="Pop (apply and remove)">
            <Button
              size="small"
              type="primary"
              icon={<DownloadOutlined />}
              onClick={() => handlePopStash(record.index)}
            >
              Pop
            </Button>
          </Tooltip>
          <Tooltip title="Apply (keep in stash)">
            <Button
              size="small"
              icon={<CheckCircleOutlined />}
              onClick={() => handleApplyStash(record.index)}
            >
              Apply
            </Button>
          </Tooltip>
          <Popconfirm
            title="Drop stash"
            description={`Delete stash "${record.name}"?`}
            onConfirm={() => handleDropStash(record.index)}
            okText="Yes"
            cancelText="No"
            okButtonProps={{ danger: true }}
          >
            <Tooltip title="Delete stash">
              <Button size="small" danger icon={<DeleteOutlined />} />
            </Tooltip>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <>
      <Button
        icon={<HistoryOutlined />}
        onClick={() => setModalOpen(true)}
      >
        Stash Manager
      </Button>

      <Modal
        title="Git Stash Manager"
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        footer={null}
        width="80%"
      >
        <Space direction="vertical" size="middle" style={{ width: "100%" }}>
          <Space.Compact style={{ width: "100%" }}>
            <Input
              placeholder="Stash message (optional)"
              value={stashMessage}
              onChange={(e) => setStashMessage(e.target.value)}
              onPressEnter={handleCreateStash}
            />
            <Button
              type="primary"
              icon={<SaveOutlined />}
              onClick={handleCreateStash}
              loading={isCreating}
            >
              Create Stash
            </Button>
          </Space.Compact>

          <Table
            dataSource={stashes}
            columns={columns}
            rowKey="name"
            loading={isLoading}
            pagination={{ pageSize: 10 }}
            size="small"
            locale={{
              emptyText: "No stashes found. Create one to save your changes temporarily!",
            }}
          />
        </Space>
      </Modal>
    </>
  );
};
