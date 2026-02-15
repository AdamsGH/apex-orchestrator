import { useState } from "react";
import { Card, Button, Space, Typography, Tag } from "antd";
import {
  UpOutlined,
  DownOutlined,
  FileTextOutlined,
  CloseOutlined,
} from "@ant-design/icons";
import { LiveLogStream } from "../../components/LiveLogStream";

const { Text } = Typography;

interface LogsPanelProps {
  runId: string;
}

export const LogsPanel: React.FC<LogsPanelProps> = ({ runId }) => {
  const [collapsed, setCollapsed] = useState(true);
  const [closed, setClosed] = useState(false);

  // Always render panel in collapsed state initially (not closed)
  // This ensures the logs panel is always visible at bottom

  if (closed) {
    // Show floating button to reopen
    return (
      <div
        style={{
          position: "fixed",
          bottom: 16,
          right: 16,
          zIndex: 1000,
        }}
      >
        <Button
          type="primary"
          icon={<FileTextOutlined />}
          onClick={() => {
            setClosed(false);
            setCollapsed(false);
          }}
        >
          Show Logs
        </Button>
      </div>
    );
  }

  const panelHeight = collapsed ? 60 : 400;

  return (
    <Card
      style={{
        position: "fixed",
        left: 200,
        right: 0,
        bottom: 0,
        height: panelHeight,
        zIndex: 999,
        borderRadius: collapsed ? "8px 8px 0 0" : "8px 8px 0 0",
        transition: "height 0.3s ease",
        boxShadow: "0 -4px 12px rgba(0, 0, 0, 0.15)",
      }}
      styles={{
        body: {
          padding: collapsed ? 12 : 16,
          height: "100%",
          overflow: "hidden",
        },
      }}
    >
      {/* Header */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: collapsed ? 0 : 8,
        }}
      >
        <Space>
          <FileTextOutlined style={{ fontSize: 18 }} />
          <Text strong>Live Logs</Text>
          <Tag color="processing">Real-time</Tag>
        </Space>

        <Space>
          <Button
            size="small"
            type="text"
            icon={collapsed ? <UpOutlined /> : <DownOutlined />}
            onClick={() => setCollapsed(!collapsed)}
          >
            {collapsed ? "Expand" : "Collapse"}
          </Button>
          <Button
            size="small"
            type="text"
            icon={<CloseOutlined />}
            onClick={() => setClosed(true)}
          >
            Close
          </Button>
        </Space>
      </div>

      {/* Log content */}
      {!collapsed && (
        <div style={{ height: "calc(100% - 48px)", overflow: "hidden" }}>
          <LiveLogStream runId={runId} />
        </div>
      )}
    </Card>
  );
};
