import React, { useMemo } from "react";
import { Card, Row, Col, Statistic, Table, Tag, Space, Typography } from "antd";
import {
  DollarOutlined,
  ClockCircleOutlined,
  ThunderboltOutlined,
  RobotOutlined,
  CheckCircleOutlined,
  WarningOutlined,
} from "@ant-design/icons";

const { Title, Text } = Typography;

interface MetricsPanelProps {
  data: any;
  runId?: string;
}

interface AggregatedMetrics {
  totalCost: number;
  totalTokens: number;
  totalDuration: number;
  phaseMetrics: {
    phase: string;
    cost: number;
    tokens: number;
    duration: number;
    model: string;
    cacheHit: boolean;
  }[];
  workerMetrics: {
    workerId: string;
    cost: number;
    duration: number;
    subtask: string;
    cacheHit: boolean;
  }[];
  modelBreakdown: {
    model: string;
    cost: number;
    tokens: number;
    count: number;
  }[];
}

export const MetricsPanel: React.FC<MetricsPanelProps> = ({ data }) => {
  const metrics: AggregatedMetrics = useMemo(() => {
    if (!data?.nodes) {
      return {
        totalCost: 0,
        totalTokens: 0,
        totalDuration: 0,
        phaseMetrics: [],
        workerMetrics: [],
        modelBreakdown: [],
      };
    }

    let totalCost = 0;
    let totalTokens = 0;
    let totalDuration = 0;
    const phaseMetrics: any[] = [];
    const workerMetrics: any[] = [];
    const modelMap = new Map<string, { cost: number; tokens: number; count: number }>();

    // Process all nodes
    for (const node of data.nodes) {
      const nodeMetrics = node.data?.metrics;
      if (!nodeMetrics) continue;

      const cost = nodeMetrics.cost || 0;
      const tokens = nodeMetrics.tokens || 0;
      const duration = nodeMetrics.duration || 0;
      const model = nodeMetrics.model || "unknown";
      const cacheHit = nodeMetrics.cache_hit || false;

      totalCost += cost;
      totalTokens += tokens;
      totalDuration += duration;

      // Track by model
      if (model && model !== "unknown") {
        const existing = modelMap.get(model) || { cost: 0, tokens: 0, count: 0 };
        existing.cost += cost;
        existing.tokens += tokens;
        existing.count += 1;
        modelMap.set(model, existing);
      }

      // Categorize as phase or worker
      if (node.data?.type === "worker") {
        workerMetrics.push({
          workerId: node.id,
          cost,
          duration,
          subtask: node.data?.subtask || "N/A",
          cacheHit: cacheHit,
        });
      } else if (cost > 0 || tokens > 0 || duration > 0) {
        phaseMetrics.push({
          phase: node.label,
          cost,
          tokens,
          duration,
          model: model.split("/").pop() || model,
          cacheHit: cacheHit,
        });
      }
    }

    // Convert model map to array
    const modelBreakdown = Array.from(modelMap.entries()).map(([model, stats]) => ({
      model: model.split("/").pop() || model,
      cost: stats.cost,
      tokens: stats.tokens,
      count: stats.count,
    }));

    return {
      totalCost,
      totalTokens,
      totalDuration,
      phaseMetrics,
      workerMetrics,
      modelBreakdown,
    };
  }, [data]);

  const phaseColumns = [
    {
      title: "Phase",
      dataIndex: "phase",
      key: "phase",
      render: (phase: string) => <Text strong>{phase}</Text>,
    },
    {
      title: "Cost",
      dataIndex: "cost",
      key: "cost",
      render: (cost: number) => (
        <Text type={cost > 0 ? "success" : "secondary"}>
          ${cost.toFixed(4)}
        </Text>
      ),
      sorter: (a: any, b: any) => a.cost - b.cost,
    },
    {
      title: "Tokens",
      dataIndex: "tokens",
      key: "tokens",
      render: (tokens: number) => tokens.toLocaleString(),
      sorter: (a: any, b: any) => a.tokens - b.tokens,
    },
    {
      title: "Duration",
      dataIndex: "duration",
      key: "duration",
      render: (duration: number) => `${duration.toFixed(2)}s`,
      sorter: (a: any, b: any) => a.duration - b.duration,
    },
    {
      title: "Model",
      dataIndex: "model",
      key: "model",
      render: (model: string) => model && <Tag>{model}</Tag>,
    },
    {
      title: "Cache",
      dataIndex: "cacheHit",
      key: "cacheHit",
      width: 80,
      render: (hit: boolean) =>
        hit ? <Tag color="green">HIT</Tag> : <Tag color="default">MISS</Tag>,
    },
  ];

  const workerColumns = [
    {
      title: "Worker",
      dataIndex: "workerId",
      key: "workerId",
      render: (id: string) => <Text code>{id}</Text>,
    },
    {
      title: "Subtask",
      dataIndex: "subtask",
      key: "subtask",
      ellipsis: true,
    },
    {
      title: "Cost",
      dataIndex: "cost",
      key: "cost",
      render: (cost: number) => `$${cost.toFixed(4)}`,
      sorter: (a: any, b: any) => a.cost - b.cost,
    },
    {
      title: "Duration",
      dataIndex: "duration",
      key: "duration",
      render: (duration: number) => `${duration.toFixed(2)}s`,
      sorter: (a: any, b: any) => a.duration - b.duration,
    },
    {
      title: "Cache",
      dataIndex: "cacheHit",
      key: "cacheHit",
      width: 80,
      render: (hit: boolean) =>
        hit ? <Tag color="green">HIT</Tag> : <Tag color="default">MISS</Tag>,
    },
  ];

  const modelColumns = [
    {
      title: "Model",
      dataIndex: "model",
      key: "model",
      render: (model: string) => <Tag color="blue">{model}</Tag>,
    },
    {
      title: "Usage Count",
      dataIndex: "count",
      key: "count",
      render: (count: number) => <Text>{count}x</Text>,
    },
    {
      title: "Total Cost",
      dataIndex: "cost",
      key: "cost",
      render: (cost: number) => (
        <Text type="success">${cost.toFixed(4)}</Text>
      ),
      sorter: (a: any, b: any) => a.cost - b.cost,
    },
    {
      title: "Total Tokens",
      dataIndex: "tokens",
      key: "tokens",
      render: (tokens: number) => tokens.toLocaleString(),
      sorter: (a: any, b: any) => a.tokens - b.tokens,
    },
  ];

  const subtaskStats = useMemo(() => {
    if (!data?.subtasks) return { total: 0, completed: 0, failed: 0 };
    const total = data.subtasks.length;
    const completed = data.subtasks.filter((st: any) =>
      st.status === "completed" || st.result?.success
    ).length;
    const failed = data.subtasks.filter((st: any) =>
      st.status === "failed" || (st.result && !st.result.success)
    ).length;
    return { total, completed, failed };
  }, [data?.subtasks]);

  return (
    <div style={{ padding: "24px 24px 80px 24px", maxHeight: "calc(100vh - 160px)", overflowY: "auto" }}>
      <Title level={4}>Execution Metrics</Title>

      {/* Summary Cards */}
      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={6}>
          <Card>
            <Statistic
              title="Total Cost"
              value={metrics.totalCost}
              precision={4}
              prefix={<DollarOutlined />}
              valueStyle={{ color: "#52c41a" }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="Total Tokens"
              value={metrics.totalTokens}
              prefix={<ThunderboltOutlined />}
              valueStyle={{ color: "#faad14" }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="Total Duration"
              value={metrics.totalDuration}
              precision={2}
              suffix="s"
              prefix={<ClockCircleOutlined />}
              valueStyle={{ color: "#1677ff" }}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card>
            <Statistic
              title="Subtasks"
              value={subtaskStats.total}
              prefix={<RobotOutlined />}
              suffix={
                <Space size={4} style={{ fontSize: 14, marginLeft: 8 }}>
                  <CheckCircleOutlined style={{ color: "#52c41a" }} />
                  <Text type="success">{subtaskStats.completed}</Text>
                  {subtaskStats.failed > 0 && (
                    <>
                      <WarningOutlined style={{ color: "#ff4d4f" }} />
                      <Text type="danger">{subtaskStats.failed}</Text>
                    </>
                  )}
                </Space>
              }
            />
          </Card>
        </Col>
      </Row>

      {/* Phase Metrics Table */}
      {metrics.phaseMetrics.length > 0 && (
        <Card title="Phase Breakdown" style={{ marginBottom: 16 }}>
          <Table
            dataSource={metrics.phaseMetrics}
            columns={phaseColumns}
            pagination={false}
            size="small"
            rowKey="phase"
          />
        </Card>
      )}

      {/* Model Breakdown */}
      {metrics.modelBreakdown.length > 0 && (
        <Card title="Model Usage" style={{ marginBottom: 16 }}>
          <Table
            dataSource={metrics.modelBreakdown}
            columns={modelColumns}
            pagination={false}
            size="small"
            rowKey="model"
          />
        </Card>
      )}

      {/* Worker Metrics Table */}
      {metrics.workerMetrics.length > 0 && (
        <Card title="Worker Performance">
          <Table
            dataSource={metrics.workerMetrics}
            columns={workerColumns}
            pagination={false}
            size="small"
            rowKey="workerId"
          />
        </Card>
      )}

      {/* Wave Info */}
      {data?.waves && (
        <Card title="Wave Structure" style={{ marginTop: 16 }}>
          <Space direction="vertical" style={{ width: "100%" }}>
            <Text>Total waves: {data.waves.length}</Text>
            {data.waves.map((wave: number[], idx: number) => (
              <div key={idx}>
                <Tag color="blue">Wave {idx + 1}</Tag>
                <Text type="secondary">
                  {wave.length} subtask{wave.length !== 1 ? "s" : ""} ({wave.join(", ")})
                </Text>
              </div>
            ))}
          </Space>
        </Card>
      )}
    </div>
  );
};
