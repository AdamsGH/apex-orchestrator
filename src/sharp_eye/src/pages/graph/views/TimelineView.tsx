import React, { useMemo } from "react";
import { Card, Timeline, Tag, Space, Typography, Empty, Divider } from "antd";
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  CloseCircleOutlined,
  ThunderboltOutlined,
  FileTextOutlined,
} from "@ant-design/icons";

const { Title, Text } = Typography;

interface TimelineViewProps {
  data: any;
  runId?: string;
}

export const TimelineView: React.FC<TimelineViewProps> = ({ data }) => {
  const timelineItems = useMemo(() => {
    if (!data?.nodes) return [];

    const items: any[] = [];

    // Add phase nodes in order
    const phaseOrder = [
      "analyzing",
      "decomposing",
      "reviewing",
      "executing",
      "validating",
      "committing",
    ];

    phaseOrder.forEach((phaseId) => {
      const node = data.nodes.find((n: any) => n.id === phaseId);
      if (!node) return;

      const metrics = node.data?.metrics;
      const isCurrent = node.id === data.current_node;
      const hasMetrics = metrics && (metrics.cost > 0 || metrics.duration > 0);

      let color = "gray";
      let icon = <ClockCircleOutlined />;

      if (isCurrent) {
        color = "blue";
        icon = <ThunderboltOutlined />;
      } else if (hasMetrics) {
        color = "green";
        icon = <CheckCircleOutlined />;
      }

      items.push({
        color,
        dot: icon,
        children: (
          <Card size="small" style={{ marginBottom: 8 }}>
            <Space direction="vertical" size={4} style={{ width: "100%" }}>
              <Space style={{ width: "100%", justifyContent: "space-between" }}>
                <Text strong>{node.label}</Text>
                {isCurrent && <Tag color="processing">Current</Tag>}
              </Space>

              {hasMetrics && (
                <>
                  <Divider style={{ margin: "8px 0" }} />
                  <Space size={16}>
                    {metrics.cost > 0 && (
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        💰 ${metrics.cost.toFixed(4)}
                      </Text>
                    )}
                    {metrics.duration > 0 && (
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        ⏱️ {metrics.duration.toFixed(2)}s
                      </Text>
                    )}
                    {metrics.tokens > 0 && (
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        🔤 {metrics.tokens} tokens
                      </Text>
                    )}
                  </Space>
                  {metrics.model && (
                    <Tag style={{ fontSize: 10 }}>
                      {metrics.model.split("/").pop()}
                    </Tag>
                  )}
                </>
              )}
            </Space>
          </Card>
        ),
      });
    });

    // Add worker nodes if any
    const workerNodes = data.nodes.filter((n: any) =>
      n.id.startsWith("worker-")
    );

    if (workerNodes.length > 0) {
      items.push({
        color: "blue",
        dot: <ThunderboltOutlined />,
        children: (
          <Card size="small" style={{ marginBottom: 8 }}>
            <Space direction="vertical" size={8} style={{ width: "100%" }}>
              <Text strong>Parallel Execution ({workerNodes.length} workers)</Text>
              <Divider style={{ margin: 0 }} />

              {workerNodes.map((worker: any) => {
                const metrics = worker.data?.metrics;
                const isSuccess = worker.data?.status === "success";

                return (
                  <Card
                    key={worker.id}
                    size="small"
                    style={{
                      background: isSuccess
                        ? "rgba(82, 196, 26, 0.1)"
                        : "rgba(255, 77, 79, 0.1)",
                      border: `1px solid ${
                        isSuccess ? "#52c41a" : "#ff4d4f"
                      }`,
                    }}
                    styles={{ body: { padding: 8 } }}
                  >
                    <Space
                      direction="vertical"
                      size={4}
                      style={{ width: "100%" }}
                    >
                      <Space style={{ justifyContent: "space-between", width: "100%" }}>
                        <Space>
                          {isSuccess ? (
                            <CheckCircleOutlined style={{ color: "#52c41a" }} />
                          ) : (
                            <CloseCircleOutlined style={{ color: "#ff4d4f" }} />
                          )}
                          <Text strong style={{ fontSize: 12 }}>
                            {worker.label}
                          </Text>
                        </Space>
                        <Tag
                          color={isSuccess ? "success" : "error"}
                          style={{ fontSize: 10 }}
                        >
                          {worker.data?.status}
                        </Tag>
                      </Space>

                      {worker.data?.subtask && (
                        <Text
                          type="secondary"
                          style={{ fontSize: 11 }}
                          ellipsis={{ tooltip: worker.data.subtask }}
                        >
                          <FileTextOutlined style={{ marginRight: 4 }} />
                          {worker.data.subtask}
                        </Text>
                      )}

                      {metrics && (
                        <Space size={12} style={{ marginTop: 4 }}>
                          {metrics.cost > 0 && (
                            <Text type="secondary" style={{ fontSize: 11 }}>
                              ${metrics.cost.toFixed(4)}
                            </Text>
                          )}
                          {metrics.duration > 0 && (
                            <Text type="secondary" style={{ fontSize: 11 }}>
                              {metrics.duration.toFixed(2)}s
                            </Text>
                          )}
                        </Space>
                      )}
                    </Space>
                  </Card>
                );
              })}
            </Space>
          </Card>
        ),
      });
    }

    // Add final status
    if (data.status) {
      const isDone = data.status === "done";
      const isFailed = data.status === "failed";

      items.push({
        color: isDone ? "green" : isFailed ? "red" : "gray",
        dot: isDone ? (
          <CheckCircleOutlined />
        ) : isFailed ? (
          <CloseCircleOutlined />
        ) : (
          <ClockCircleOutlined />
        ),
        children: (
          <Card size="small">
            <Space>
              <Text strong>Status:</Text>
              <Tag
                color={
                  isDone ? "success" : isFailed ? "error" : "processing"
                }
              >
                {data.status.toUpperCase()}
              </Tag>
            </Space>
          </Card>
        ),
      });
    }

    return items;
  }, [data]);

  if (timelineItems.length === 0) {
    return (
      <div style={{ padding: 24 }}>
        <Empty description="No timeline data available" />
      </div>
    );
  }

  return (
    <div
      style={{
        padding: "24px 24px 80px 24px",
        maxHeight: "calc(100vh - 160px)",
        overflowY: "auto",
      }}
    >
      <Title level={4}>Execution Timeline</Title>
      <Text type="secondary" style={{ display: "block", marginBottom: 24 }}>
        Sequential view of execution phases and parallel worker execution
      </Text>

      <Timeline mode="left" items={timelineItems} />

      {data?.subtasks && data.subtasks.length > 0 && (
        <Card
          title="Subtasks Summary"
          size="small"
          style={{ marginTop: 24 }}
        >
          <Space direction="vertical" style={{ width: "100%" }}>
            <Text>Total subtasks: {data.subtasks.length}</Text>
            {data.waves && (
              <Text type="secondary">
                Executed in {data.waves.length} wave
                {data.waves.length !== 1 ? "s" : ""}
              </Text>
            )}
          </Space>
        </Card>
      )}
    </div>
  );
};
