import { Handle, Position, type NodeProps } from "@xyflow/react";
import { Card } from "antd";
import { StatusTag } from "../../../components/StatusTag";

interface GraphNodeData {
  label?: string;
  status?: string;
  isCurrent?: boolean;
  [key: string]: unknown;
}

export const GraphNode: React.FC<NodeProps> = ({ data }) => {
  const d = data as GraphNodeData;

  return (
    <div>
      <Handle type="target" position={Position.Left} />
      <Card
        size="small"
        style={{
          minWidth: 140,
          border: d.isCurrent ? "2px solid #1677ff" : "1px solid #333",
          background: d.isCurrent ? "#111d2c" : "#1a1a1a",
        }}
      >
        <div style={{ textAlign: "center" }}>
          <div style={{ fontWeight: 600, marginBottom: 4 }}>
            {d.label ?? "Node"}
          </div>
          {d.status && <StatusTag status={String(d.status)} />}
        </div>
      </Card>
      <Handle type="source" position={Position.Right} />
    </div>
  );
};
