import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Card, Space, Typography, Tag, Divider } from "antd";
import {
  DollarOutlined,
  ClockCircleOutlined,
  ThunderboltOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  StopOutlined,
  BranchesOutlined,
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
  completion?: "success" | "failed" | "cancelled";
  branch?: string;
  [key: string]: unknown;
}

export const GraphNode: React.FC<NodeProps> = ({ data }) => {
  const d = data as GraphNodeData;
  const isWorker = d.type === "worker";
  const metrics = d.metrics;

  // Determine border color based on completion status
  let borderColor = "#333";
  let backgroundColor = "#1a1a1a";

  if (d.isCurrent) {
    borderColor = "#1677ff";
    backgroundColor = "#111d2c";
  } else if (d.completion === "success") {
    borderColor = "#52c41a";
    backgroundColor = "#0d1f0d";
  } else if (d.completion === "failed") {
    borderColor = "#ff4d4f";
    backgroundColor = "#1f0d0d";
  } else if (d.completion === "cancelled") {
    borderColor = "#faad14";
    backgroundColor = "#1f1a0d";
  } else if (isWorker) {
    backgroundColor = "#0f1419";
  }

  return (
    <div>
      <Handle type="target" position={Position.Left} />
      <Card
        size="small"
        style={{
          minWidth: isWorker ? 180 : 160,
          border: `2px solid ${borderColor}`,
          background: backgroundColor,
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

          {/* Completion status for committing node */}
          {d.completion && (
            <>
              <Divider style={{ margin: "8px 0" }} />
              <Space direction="vertical" size={4} style={{ width: "100%" }}>
                {d.completion === "success" && (
                  <div
                    style={{
                      fontSize: 12,
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                      color: "#52c41a",
                    }}
                  >
                    <CheckCircleOutlined />
                    <Text style={{ fontSize: 12, color: "#52c41a" }}>
                      Committed
                    </Text>
                  </div>
                )}

                {d.completion === "failed" && (
                  <div
                    style={{
                      fontSize: 12,
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                      color: "#ff4d4f",
                    }}
                  >
                    <CloseCircleOutlined />
                    <Text style={{ fontSize: 12, color: "#ff4d4f" }}>
                      Failed
                    </Text>
                  </div>
                )}

                {d.completion === "cancelled" && (
                  <div
                    style={{
                      fontSize: 12,
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                      color: "#faad14",
                    }}
                  >
                    <StopOutlined />
                    <Text style={{ fontSize: 12, color: "#faad14" }}>
                      Cancelled
                    </Text>
                  </div>
                )}

                {/* Branch name for successful commits */}
                {d.branch && d.completion === "success" && (
                  <div
                    style={{
                      fontSize: 10,
                      display: "flex",
                      alignItems: "center",
                      gap: 4,
                      color: "#1677ff",
                    }}
                  >
                    <BranchesOutlined style={{ fontSize: 10 }} />
                    <Text
                      style={{
                        fontSize: 10,
                        color: "#1677ff",
                        fontFamily: "monospace",
                      }}
                      ellipsis={{ tooltip: d.branch }}
                    >
                      {d.branch}
                    </Text>
                  </div>
                )}
              </Space>
            </>
          )}
        </div>
      </Card>
      <Handle type="source" position={Position.Right} />
    </div>
  );
};
