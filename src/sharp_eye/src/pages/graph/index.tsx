import { useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { useCustom } from "@refinedev/core";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  useNodesState,
  useEdgesState,
  ReactFlowProvider,
  type Node,
  type Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./graph.css";
import { GraphNode } from "./nodes/GraphNode";
import { GraphControls } from "./GraphControls";
import { ReviewPanel } from "./editor/ReviewPanel";
import { LogsPanel } from "./LogsPanel";

interface GraphData {
  nodes: {
    id: string;
    label: string;
    position: { x: number; y: number };
    data: Record<string, unknown>;
    type?: string;
  }[];
  edges: {
    source: string;
    target: string;
    label?: string;
  }[];
  current_node?: string;
  status?: string;
  subtasks?: any[];
  waves?: number[][];
}

const nodeTypes = { graphNode: GraphNode };

const GraphContent: React.FC = () => {
  const { runId } = useParams<{ runId: string }>();
  const [isEditing, setIsEditing] = useState(false);

  const url = runId ? `/api/graph/${runId}` : "/api/graph";

  const { data, isLoading, refetch } = useCustom<GraphData>({
    url,
    method: "get",
    queryOptions: {
      // Pause polling when editing to prevent state conflicts
      refetchInterval: runId && !isEditing ? 2000 : false,
    },
  });

  // Force refetch when editing ends
  useEffect(() => {
    if (!isEditing && runId) {
      refetch();
    }
  }, [isEditing, runId, refetch]);

  const graphData = data?.data;

  const initialNodes: Node[] = useMemo(() => {
    if (!graphData?.nodes) return [];
    return graphData.nodes.map((n) => ({
      id: n.id,
      type: "graphNode",
      position: n.position,
      data: {
        label: n.label,
        isCurrent: n.id === graphData.current_node,
        ...n.data,
      },
    }));
  }, [graphData]);

  const initialEdges: Edge[] = useMemo(() => {
    if (!graphData?.edges) return [];
    return graphData.edges.map((e, i) => ({
      id: `e-${i}`,
      source: e.source,
      target: e.target,
      label: e.label ?? undefined,
      animated: graphData.current_node
        ? e.source === graphData.current_node
        : false,
      style: { stroke: "#555" },
    }));
  }, [graphData]);

  const [nodes, setNodes, onNodesChange] = useNodesState(initialNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(initialEdges);

  useEffect(() => {
    setNodes(initialNodes);
    setEdges(initialEdges);
  }, [initialNodes, initialEdges, setNodes, setEdges]);

  if (isLoading) {
    return <div style={{ padding: 24 }}>Loading graph...</div>;
  }

  return (
    <div
      style={{
        position: "fixed",
        top: 64,
        left: 200,
        right: 0,
        bottom: 0,
        zIndex: 1,
      }}
    >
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
          nodeColor={(node) =>
            node.data?.isCurrent ? "#1677ff" : "#333"
          }
          style={{ background: "#1a1a1a", bottom: 16, right: 16 }}
          position="bottom-right"
        />
        <GraphControls
          nodeCount={nodes.length}
          edgeCount={edges.length}
          runId={runId}
          currentNode={graphData?.current_node}
        />
        {runId && graphData?.status && graphData?.subtasks && graphData?.waves && (
          <ReviewPanel
            runId={runId}
            status={graphData.status}
            subtasks={graphData.subtasks}
            waves={graphData.waves}
            onEditingChange={setIsEditing}
          />
        )}
      </ReactFlow>
      {runId && <LogsPanel runId={runId} />}
    </div>
  );
};

export const GraphPage: React.FC = () => {
  return (
    <ReactFlowProvider>
      <GraphContent />
    </ReactFlowProvider>
  );
};
