import React, { useEffect, useMemo } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  Controls,
  MiniMap,
  useNodesState,
  useEdgesState,
  type Node,
  type Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { GraphNode } from "../nodes/GraphNode";

interface PipelineViewProps {
  data: any;
  runId?: string;
}

const nodeTypes = { graphNode: GraphNode };

export const PipelineView: React.FC<PipelineViewProps> = ({ data }) => {
  const initialNodes: Node[] = useMemo(() => {
    if (!data?.nodes) return [];
    return data.nodes.map((n: any) => ({
      id: n.id,
      type: "graphNode",
      position: n.position,
      data: {
        label: n.label,
        isCurrent: n.id === data.current_node,
        ...n.data,
      },
    }));
  }, [data]);

  const initialEdges: Edge[] = useMemo(() => {
    if (!data?.edges) return [];
    return data.edges.map((e: any, i: number) => ({
      id: `e-${i}`,
      source: e.source,
      target: e.target,
      label: e.label ?? undefined,
      animated: data.current_node ? e.source === data.current_node : false,
      style: { stroke: "#555" },
    }));
  }, [data]);

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  useEffect(() => {
    setNodes(initialNodes);
    setEdges(initialEdges);
  }, [initialNodes, initialEdges, setNodes, setEdges]);

  return (
    <ReactFlowProvider>
      <div style={{ height: "calc(100vh - 160px)", width: "100%" }}>
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          nodeTypes={nodeTypes}
          fitView
          fitViewOptions={{ padding: 0.3 }}
          proOptions={{ hideAttribution: true }}
        >
          <Background />
          <Controls style={{ bottom: 16, left: 16 }} />
          <MiniMap
            nodeColor={(node) => (node.data?.isCurrent ? "#1677ff" : "#333")}
            style={{ background: "#1a1a1a", bottom: 16, right: 16 }}
            position="bottom-right"
          />
        </ReactFlow>
      </div>
    </ReactFlowProvider>
  );
};
