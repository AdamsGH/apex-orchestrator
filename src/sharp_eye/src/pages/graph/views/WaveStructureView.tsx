import React, { useMemo } from "react";
import { Card, Tag, Space, Typography, Divider, Empty, Tooltip } from "antd";
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  CloseCircleOutlined,
  FileTextOutlined,
  ThunderboltOutlined,
  DollarOutlined,
} from "@ant-design/icons";

const { Title, Text } = Typography;

interface WaveStructureViewProps {
  data: any;
  runId?: string;
}

interface SubtaskInfo {
  id: number;
  description: string;
  files: string[];
  status: string;
  model: string;
  result?: any;
  dependsOn: number[];
}

export const WaveStructureView: React.FC<WaveStructureViewProps> = ({ data }) => {
  const waveData = useMemo(() => {
    if (!data?.waves || !data?.subtasks) {
      return [];
    }

    // Create a map of subtask ID to subtask info
    const subtaskMap = new Map<number, SubtaskInfo>();
    data.subtasks.forEach((st: any) => {
      subtaskMap.set(st.id, {
        id: st.id,
        description: st.description,
        files: st.files || [],
        status: st.status,
        model: st.model,
        result: st.result,
        dependsOn: st.depends_on || [],
      });
    });

    // Map waves to subtask info
    return data.waves.map((wave: number[], waveIdx: number) => ({
      waveNumber: waveIdx + 1,
      subtasks: wave.map((subtaskId) => subtaskMap.get(subtaskId)).filter(Boolean),
    }));
  }, [data]);

  const getStatusIcon = (status: string, result?: any) => {
    if (result?.success || status === "completed") {
      return <CheckCircleOutlined style={{ color: "#52c41a", fontSize: 18 }} />;
    }
    if (result && !result.success) {
      return <CloseCircleOutlined style={{ color: "#ff4d4f", fontSize: 18 }} />;
    }
    if (status === "running") {
      return <ThunderboltOutlined style={{ color: "#faad14", fontSize: 18 }} />;
    }
    return <ClockCircleOutlined style={{ color: "#888", fontSize: 18 }} />;
  };

  const getStatusColor = (status: string, result?: any) => {
    if (result?.success || status === "completed") return "rgba(82, 196, 26, 0.15)";
    if (result && !result.success) return "rgba(255, 77, 79, 0.15)";
    if (status === "running") return "rgba(250, 173, 20, 0.15)";
    return "rgba(255, 255, 255, 0.05)";
  };

  const getBorderColor = (status: string, result?: any) => {
    if (result?.success || status === "completed") return "#52c41a";
    if (result && !result.success) return "#ff4d4f";
    if (status === "running") return "#faad14";
    return "#434343";
  };

  const getModelDisplayName = (subtask: SubtaskInfo): string => {
    // Use actual executed model if available, otherwise use planned alias
    const model = subtask.result?.model || subtask.model;

    // Strip "openrouter/" or "openrouter/anthropic/" prefix if present
    if (model.includes("/")) {
      const parts = model.split("/");
      return parts[parts.length - 1]; // Return last part (e.g., "claude-sonnet-4.5")
    }

    return model;
  };

  if (waveData.length === 0) {
    return (
      <div style={{ padding: 24 }}>
        <Empty description="No wave data available" />
      </div>
    );
  }

  return (
    <div style={{ padding: "24px 24px 80px 24px", maxHeight: "calc(100vh - 160px)", overflowY: "auto" }}>
      <Title level={4}>Wave-Based Execution Structure</Title>
      <Text type="secondary" style={{ display: "block", marginBottom: 24 }}>
        Subtasks are organized into waves based on their dependencies. Subtasks in the same wave can execute in parallel.
      </Text>

      <Space direction="vertical" size="large" style={{ width: "100%", display: "flex" }}>
        {waveData.map((wave: any) => (
          <Card
            key={wave.waveNumber}
            title={
              <Space>
                <Tag color="blue" style={{ fontSize: 14 }}>
                  Wave {wave.waveNumber}
                </Tag>
                <Text type="secondary">
                  {wave.subtasks.length} subtask{wave.subtasks.length !== 1 ? "s" : ""}
                </Text>
              </Space>
            }
            style={{
              background: "rgba(255, 255, 255, 0.03)",
              border: "2px solid #434343",
            }}
          >
            <Space
              direction="horizontal"
              size="middle"
              style={{
                width: "100%",
                display: "flex",
                overflowX: "auto",
                paddingBottom: 8,
              }}
            >
              {wave.subtasks.map((subtask: SubtaskInfo) => (
                <Card
                  key={subtask.id}
                  size="small"
                  style={{
                    minWidth: 300,
                    maxWidth: 400,
                    minHeight: 180,
                    display: "flex",
                    flexDirection: "column",
                    background: getStatusColor(subtask.status, subtask.result),
                    border: `2px solid ${getBorderColor(subtask.status, subtask.result)}`,
                  }}
                  styles={{
                    body: { padding: 12, flex: 1, display: "flex", flexDirection: "column" },
                  }}
                >
                  {/* Header */}
                  <Space style={{ width: "100%", justifyContent: "space-between", marginBottom: 4 }}>
                    <Space>
                      {getStatusIcon(subtask.status, subtask.result)}
                      <Text strong style={{ fontSize: 14 }}>Subtask #{subtask.id}</Text>
                    </Space>
                    <Tooltip title={subtask.result?.model || subtask.model}>
                      <Tag color={subtask.result?.model ? "blue" : "default"} style={{ fontSize: 11 }}>
                        {getModelDisplayName(subtask)}
                      </Tag>
                    </Tooltip>
                  </Space>

                  <Divider style={{ margin: "8px 0" }} />

                  {/* Description */}
                  <div
                    style={{
                      marginBottom: 8,
                      flex: 1,
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      display: "-webkit-box",
                      WebkitLineClamp: 3,
                      WebkitBoxOrient: "vertical",
                    }}
                    title={subtask.description}
                  >
                    <Text style={{ fontSize: 12 }}>
                      {subtask.description}
                    </Text>
                  </div>

                  {/* Files */}
                  {subtask.files.length > 0 && (
                    <div style={{ marginTop: 8 }}>
                      <Space size={4} wrap>
                        <FileTextOutlined style={{ fontSize: 12, color: "#888" }} />
                        {subtask.files.map((file: string, idx: number) => (
                          <Tag key={idx} style={{ fontSize: 11, margin: 0 }}>
                            {file}
                          </Tag>
                        ))}
                      </Space>
                    </div>
                  )}

                  {/* Dependencies */}
                  {subtask.dependsOn.length > 0 && (
                    <div style={{ marginTop: 8 }}>
                      <Text type="secondary" style={{ fontSize: 11 }}>
                        Depends on: {subtask.dependsOn.join(", ")}
                      </Text>
                    </div>
                  )}

                  {/* Status and Metrics */}
                  <div style={{ marginTop: 8 }}>
                    <Space size={8} wrap>
                      <Tag
                        color={
                          subtask.result?.success || subtask.status === "completed"
                            ? "success"
                            : subtask.result && !subtask.result.success
                            ? "error"
                            : subtask.status === "running"
                            ? "processing"
                            : "default"
                        }
                        style={{ fontSize: 11 }}
                      >
                        {subtask.status}
                      </Tag>

                      {/* Metrics if available */}
                      {subtask.result && (
                        <>
                          {subtask.result.cost !== undefined && (
                            <Tooltip title="Execution cost">
                              <Tag icon={<DollarOutlined />} style={{ fontSize: 11 }}>
                                ${subtask.result.cost.toFixed(4)}
                              </Tag>
                            </Tooltip>
                          )}
                          {subtask.result.duration !== undefined && (
                            <Tooltip title="Execution duration">
                              <Tag icon={<ClockCircleOutlined />} style={{ fontSize: 11 }}>
                                {subtask.result.duration.toFixed(1)}s
                              </Tag>
                            </Tooltip>
                          )}
                          {subtask.result.tokens_used !== undefined && (
                            <Tooltip title="Tokens used">
                              <Tag icon={<ThunderboltOutlined />} style={{ fontSize: 11 }}>
                                {subtask.result.tokens_used.toLocaleString()}
                              </Tag>
                            </Tooltip>
                          )}
                        </>
                      )}
                    </Space>
                  </div>
                </Card>
              ))}
            </Space>
          </Card>
        ))}
      </Space>
    </div>
  );
};
