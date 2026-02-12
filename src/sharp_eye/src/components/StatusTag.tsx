import { Tag } from "antd";
import {
  SyncOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ClockCircleOutlined,
  LoadingOutlined,
} from "@ant-design/icons";

const STATUS_MAP: Record<string, { color: string; icon: React.ReactNode }> = {
  pending: { color: "default", icon: <ClockCircleOutlined /> },
  analyzing: { color: "processing", icon: <SyncOutlined spin /> },
  decomposing: { color: "processing", icon: <SyncOutlined spin /> },
  reviewing: { color: "warning", icon: <LoadingOutlined /> },
  executing: { color: "processing", icon: <SyncOutlined spin /> },
  validating: { color: "processing", icon: <SyncOutlined spin /> },
  committing: { color: "processing", icon: <SyncOutlined spin /> },
  running: { color: "processing", icon: <SyncOutlined spin /> },
  done: { color: "success", icon: <CheckCircleOutlined /> },
  failed: { color: "error", icon: <CloseCircleOutlined /> },
};

interface StatusTagProps {
  status?: string;
}

export const StatusTag: React.FC<StatusTagProps> = ({ status }) => {
  if (!status) return null;
  const config = STATUS_MAP[status] ?? { color: "default", icon: null };
  return (
    <Tag color={config.color} icon={config.icon}>
      {status.toUpperCase()}
    </Tag>
  );
};
