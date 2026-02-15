import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { useCustom } from "@refinedev/core";
import { Tabs } from "antd";
import "@xyflow/react/dist/style.css";
import "./graph.css";
import { ReviewPanel } from "./editor/ReviewPanel";
import { LogsPanel } from "./LogsPanel";
import { PipelineView } from "./views/PipelineView";
import { TimelineView } from "./views/TimelineView";
import { WaveStructureView } from "./views/WaveStructureView";
import { MetricsPanel } from "./views/MetricsPanel";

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

const GraphContent: React.FC = () => {
  const { runId } = useParams<{ runId: string }>();
  const [isEditing, setIsEditing] = useState(false);
  const [activeTab, setActiveTab] = useState("pipeline");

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

  if (isLoading) {
    return <div style={{ padding: 24 }}>Loading graph...</div>;
  }

  const tabItems = [
    {
      key: "pipeline",
      label: "Pipeline",
      children: graphData && <PipelineView data={graphData} runId={runId} />,
    },
    {
      key: "timeline",
      label: "Timeline",
      children: graphData && <TimelineView data={graphData} runId={runId} />,
    },
    {
      key: "waves",
      label: "Waves",
      children: graphData && (
        <WaveStructureView data={graphData} runId={runId} />
      ),
    },
    {
      key: "metrics",
      label: "Metrics",
      children: graphData && <MetricsPanel data={graphData} runId={runId} />,
    },
  ];

  return (
    <div
      style={{
        position: "fixed",
        top: 64,
        left: 200,
        right: 0,
        bottom: 0,
        zIndex: 1,
        display: "flex",
        flexDirection: "column",
      }}
    >
      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        items={tabItems}
        style={{ flex: 1, padding: "8px 16px 0 16px", margin: "-8px 0 0 0" }}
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
      {runId && <LogsPanel runId={runId} />}
    </div>
  );
};

export const GraphPage: React.FC = () => {
  return <GraphContent />;
};
