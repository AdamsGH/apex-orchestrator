import React from "react";
import { Handle, Position } from "@xyflow/react";
import { Tooltip, Space, Tag } from "antd";
import {
  DollarOutlined,
  ClockCircleOutlined,
  BgColorsOutlined,
} from "@ant-design/icons";
import "./NodeWithMetrics.css";

interface NodeData {
  label: string;
  isCurrent?: boolean;
  status?: string;
  metrics?: {
    cost?: number;
    tokens?: number;
    duration?: number;
    model?: string;
  };
  type?: string;
  completion?: string;
}

export const NodeWithMetrics: React.FC<{ data: NodeData }> = ({ data }) => {
  const getStatusColor = (status?: string) => {
    if (data.isCurrent) return "blue";
    switch (status) {
      case "success":
        return "green";
      case "failed":
        return "red";
      case "executing":
        return "orange";
      default:
        return "default";
    }
  };

  const statusColor = getStatusColor(data.status);

  return (
    <div className={`node-with-metrics status-${statusColor}`}>
      <Handle type="target" position={Position.Left} />

      <div className="node-header">
        <div className="node-label">{data.label}</div>
        {data.isCurrent && <span className="current-indicator">●</span>}
      </div>

      {data.metrics && (
        <div className="metrics-container">
          <Space size="small" direction="vertical" style={{ width: "100%" }}>
            {data.metrics.cost !== undefined && data.metrics.cost > 0 && (
              <Tooltip title={`Cost: $${data.metrics.cost.toFixed(3)}`}>
                <div className="metric-item">
                  <DollarOutlined /> ${data.metrics.cost.toFixed(3)}
                </div>
              </Tooltip>
            )}
            {data.metrics.duration !== undefined && data.metrics.duration > 0 && (
              <Tooltip title={`Duration: ${data.metrics.duration.toFixed(1)}s`}>
                <div className="metric-item">
                  <ClockCircleOutlined /> {data.metrics.duration.toFixed(1)}s
                </div>
              </Tooltip>
            )}
            {data.metrics.tokens !== undefined && data.metrics.tokens > 0 && (
              <Tooltip title={`Tokens: ${data.metrics.tokens}`}>
                <div className="metric-item">
                  <BgColorsOutlined /> {data.metrics.tokens}
                </div>
              </Tooltip>
            )}
          </Space>
        </div>
      )}

      {data.type === "worker" && (
        <Tag color={statusColor === "green" ? "success" : "error"}>
          {data.status}
        </Tag>
      )}

      <Handle type="source" position={Position.Right} />
    </div>
  );
};
