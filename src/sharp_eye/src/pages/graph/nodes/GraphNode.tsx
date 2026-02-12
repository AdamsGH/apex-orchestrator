import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Card, Space, Typography, Tag } from "antd";
import {
  DollarOutlined,
  ClockCircleOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { StatusTag } from "../../../components/StatusTag";

const { Text } = Typography;

interface GraphNodeData {
  label?: string;
  status?: string;
  isCurrent?: boolean;
  type?: string;
  metrics?: {
    cost?: number;
    tokens?: number;
    duration?: number;
    model?: string;
  };
  subtask?: string;
  [key: string]: unknown;
}

export const GraphNode: React.FC<NodeProps> = ({ data }) => {
  const d = data as GraphNodeData;
  const isWorker = d.type === "worker";
  const metrics = d.metrics;

  return (
    <div>
      <Handle type="target" position={Position.Left} />
      <Card
        size="small"
        style={{
          minWidth: isWorker ? 180 : 160,
          border: d.isCurrent ? "2px solid #1677ff" : "1px solid #333",
          background: d.isCurrent ? "#111d2c" : isWorker ? "#0f1419" : "#1a1a1a",
          cursor: "pointer",
        }}
        styles={{ body: { padding: "8px 12px" } }}
      >
        <div>
          <div
            style={{
              fontWeight: 600,
              marginBottom: 6,
              fontSize: isWorker ? 11 : 13,
            }}
          >
            {d.label ?? "Node"}
          </div>

          {d.status && (
            <div style={{ marginBottom: 6 }}>
              <StatusTag status={String(d.status)} />
            </div>
          )}

          {metrics && (
            <Space direction="vertical" size={2} style={{ width: "100%" }}>
              {metrics.cost !== undefined && metrics.cost > 0 && (
                <div style={{ fontSize: 11, display: "flex", alignItems: "center", gap: 4 }}>
                  <DollarOutlined style={{ color: "#52c41a" }} />
                  <Text style={{ fontSize: 11 }}>
                    ${metrics.cost.toFixed(4)}
                  </Text>
                </div>
              )}

              {metrics.tokens !== undefined && metrics.tokens > 0 && (
                <div style={{ fontSize: 11, display: "flex", alignItems: "center", gap: 4 }}>
                  <ThunderboltOutlined style={{ color: "#faad14" }} />
                  <Text style={{ fontSize: 11 }}>
                    {metrics.tokens.toLocaleString()} tok
                  </Text>
                </div>
              )}

              {metrics.duration !== undefined && metrics.duration > 0 && (
                <div style={{ fontSize: 11, display: "flex", alignItems: "center", gap: 4 }}>
                  <ClockCircleOutlined style={{ color: "#1677ff" }} />
                  <Text style={{ fontSize: 11 }}>
                    {metrics.duration.toFixed(1)}s
                  </Text>
                </div>
              )}

              {metrics.model && (
                <Tag
                  style={{
                    fontSize: 9,
                    padding: "0 4px",
                    margin: "4px 0 0 0",
                    lineHeight: "16px",
                  }}
                >
                  {metrics.model.split("/").pop()}
                </Tag>
              )}
            </Space>
          )}

          {isWorker && d.subtask && (
            <div
              style={{
                marginTop: 6,
                fontSize: 10,
                color: "#888",
                maxWidth: 160,
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
              }}
              title={d.subtask}
            >
              {d.subtask}
            </div>
          )}
        </div>
      </Card>
      <Handle type="source" position={Position.Right} />
    </div>
  );
};
