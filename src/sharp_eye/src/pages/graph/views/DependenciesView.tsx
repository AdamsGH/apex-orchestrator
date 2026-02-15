import React, { useMemo } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  Controls,
  MiniMap,
  type Node,
  type Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Card, Tag, Space, Typography, Empty } from "antd";
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  ClockCircleOutlined,
} from "@ant-design/icons";

const { Text, Title } = Typography;

interface DependenciesViewProps {
  data: any;
  runId?: string;
}

// Custom node component for subtasks
const SubtaskNode = ({ data }: any) => {
  const getStatusColor = () => {
    if (data.result?.success || data.status === "completed") return "#52c41a";
    if (data.result && !data.result.success) return "#ff4d4f";
    if (data.status === "running") return "#faad14";
    return "#888";
  };

  const getIcon = () => {
    if (data.result?.success || data.status === "completed") {
      return <CheckCircleOutlined style={{ color: "#52c41a" }} />;
    }
    if (data.result && !data.result.success) {
      return <CloseCircleOutlined style={{ color: "#ff4d4f" }} />;
    }
    return <ClockCircleOutlined style={{ color: "#888" }} />;
  };

  return (
    <Card
      size="small"
      style={{
        minWidth: 200,
        maxWidth: 250,
        border: `2px solid ${getStatusColor()}`,
        background: "#1f1f1f",
      }}
      styles={{
        body: { padding: 8 },
      }}
    >
      <Space direction="vertical" size={4} style={{ width: "100%" }}>
        <Space style={{ width: "100%", justifyContent: "space-between" }}>
          <Space size={4}>
            {getIcon()}
            <Text strong style={{ fontSize: 12 }}>
              Subtask #{data.id}
            </Text>
          </Space>
          <Tag style={{ fontSize: 10 }}>{data.model}</Tag>
        </Space>

        <Text
          style={{
            fontSize: 11,
            display: "block",
            marginTop: 4,
            lineHeight: "1.4",
          }}
          ellipsis={{ tooltip: data.description }}
        >
          {data.description}
        </Text>

        {data.files && data.files.length > 0 && (
          <div style={{ marginTop: 4 }}>
            {data.files.slice(0, 2).map((file: string, idx: number) => (
              <Tag key={idx} style={{ fontSize: 9, margin: "2px 2px 0 0" }}>
                {file.split("/").pop()}
              </Tag>
            ))}
            {data.files.length > 2 && (
              <Text type="secondary" style={{ fontSize: 9 }}>
                +{data.files.length - 2} more
              </Text>
            )}
          </div>
        )}
      </Space>
    </Card>
  );
};

const nodeTypes = {
  subtask: SubtaskNode,
};

export const DependenciesView: React.FC<DependenciesViewProps> = ({ data }) => {
  const { nodes, edges } = useMemo(() => {
    if (!data?.subtasks || data.subtasks.length === 0) {
      return { nodes: [], edges: [] };
    }

    // Simple layout: organize by dependencies in layers
    const subtaskMap = new Map();
    data.subtasks.forEach((st: any) => {
      subtaskMap.set(st.id, st);
    });

    // Calculate depth for each subtask based on dependencies
    const depths = new Map<number, number>();
    const calculateDepth = (subtaskId: number, visited = new Set()): number => {
      if (depths.has(subtaskId)) return depths.get(subtaskId)!;
      if (visited.has(subtaskId)) return 0; // Circular dependency protection

      visited.add(subtaskId);
      const subtask = subtaskMap.get(subtaskId);
      if (!subtask || !subtask.depends_on || subtask.depends_on.length === 0) {
        depths.set(subtaskId, 0);
        return 0;
      }

      const maxDepth = Math.max(
        ...subtask.depends_on.map((depId: number) =>
          calculateDepth(depId, new Set(visited))
        )
      );
      const depth = maxDepth + 1;
      depths.set(subtaskId, depth);
      return depth;
    };

    // Calculate depths for all subtasks
    data.subtasks.forEach((st: any) => calculateDepth(st.id));

    // Group by depth
    const layers = new Map<number, any[]>();
    depths.forEach((depth, subtaskId) => {
      if (!layers.has(depth)) layers.set(depth, []);
      layers.get(depth)!.push(subtaskMap.get(subtaskId));
    });

    // Create nodes with positions
    const nodes: Node[] = [];
    const layerSpacing = 350; // Horizontal spacing between layers
    const nodeSpacing = 120; // Vertical spacing within layer

    Array.from(layers.entries())
      .sort((a, b) => a[0] - b[0])
      .forEach(([depth, subtasks]) => {
        const layerHeight = subtasks.length * nodeSpacing;
        const startY = -layerHeight / 2;

        subtasks.forEach((subtask: any, idx: number) => {
          nodes.push({
            id: String(subtask.id),
            type: "subtask",
            position: {
              x: depth * layerSpacing,
              y: startY + idx * nodeSpacing,
            },
            data: {
              id: subtask.id,
              description: subtask.description,
              files: subtask.files || [],
              status: subtask.status,
              model: subtask.model,
              result: subtask.result,
            },
          });
        });
      });

    // Create edges from dependencies
    const edges: Edge[] = [];
    data.subtasks.forEach((subtask: any) => {
      if (subtask.depends_on && subtask.depends_on.length > 0) {
        subtask.depends_on.forEach((depId: number) => {
          edges.push({
            id: `${depId}-${subtask.id}`,
            source: String(depId),
            target: String(subtask.id),
            animated: subtask.status === "running",
            style: { stroke: "#555" },
          });
        });
      }
    });

    return { nodes, edges };
  }, [data]);

  if (nodes.length === 0) {
    return (
      <div style={{ padding: 24 }}>
        <Empty description="No subtask dependency data available" />
      </div>
    );
  }

  return (
    <ReactFlowProvider>
      <div style={{ height: "calc(100vh - 160px)", width: "100%" }}>
        <div
          style={{
            position: "absolute",
            top: 16,
            left: 16,
            zIndex: 10,
            background: "rgba(0, 0, 0, 0.8)",
            padding: "12px 16px",
            borderRadius: 8,
          }}
        >
          <Title level={5} style={{ margin: 0, marginBottom: 4 }}>
            Subtask Dependencies
          </Title>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {nodes.length} subtask{nodes.length !== 1 ? "s" : ""} • {edges.length}{" "}
            dependenc{edges.length !== 1 ? "ies" : "y"}
          </Text>
        </div>

        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: 0.2 }}
          proOptions={{ hideAttribution: true }}
        >
          <Background />
          <Controls style={{ bottom: 16, left: 16 }} />
          <MiniMap
            nodeColor={(node) => {
              const result = node.data?.result as { success?: boolean } | undefined;
              if (result?.success || node.data?.status === "completed")
                return "#52c41a";
              if (result && result.success === false) return "#ff4d4f";
              if (node.data?.status === "running") return "#faad14";
              return "#888";
            }}
            style={{ background: "#1a1a1a", bottom: 16, right: 16 }}
            position="bottom-right"
          />
        </ReactFlow>
      </div>
    </ReactFlowProvider>
  );
};
