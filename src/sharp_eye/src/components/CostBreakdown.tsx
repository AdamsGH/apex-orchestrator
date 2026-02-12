import { Card, Progress, Space, Typography, Statistic, Row, Col } from "antd";
import { DollarOutlined, ThunderboltOutlined, FileTextOutlined } from "@ant-design/icons";

const { Text } = Typography;

interface PhaseMetric {
  tokens_used: number;
  prompt_tokens: number;
  completion_tokens: number;
  cost: number;
  model: string;
  call_count: number;
}

interface WorkerResult {
  tokens_used?: number;
  cost?: number;
  model?: string;
}

interface CostBreakdownProps {
  phaseMetrics?: Record<string, PhaseMetric>;
  workerResults?: Record<number, WorkerResult>;
}

export const CostBreakdown: React.FC<CostBreakdownProps> = ({
  phaseMetrics = {},
  workerResults = {},
}) => {
  // Calculate totals
  const decomposeCost = phaseMetrics.decompose?.cost ?? 0;
  const validateCost = phaseMetrics.validate?.cost ?? 0;
  const workerCost = Object.values(workerResults).reduce(
    (sum, r) => sum + (r.cost ?? 0),
    0
  );
  const totalCost = decomposeCost + validateCost + workerCost;

  // Calculate tokens
  const decomposeTokens = phaseMetrics.decompose?.tokens_used ?? 0;
  const validateTokens = phaseMetrics.validate?.tokens_used ?? 0;
  const workerTokens = Object.values(workerResults).reduce(
    (sum, r) => sum + (r.tokens_used ?? 0),
    0
  );
  const totalTokens = decomposeTokens + validateTokens + workerTokens;

  // Calculate percentages
  const decomposePercent = totalCost > 0 ? (decomposeCost / totalCost) * 100 : 0;
  const validatePercent = totalCost > 0 ? (validateCost / totalCost) * 100 : 0;
  const workerPercent = totalCost > 0 ? (workerCost / totalCost) * 100 : 0;

  const phases = [
    {
      name: "Decompose",
      cost: decomposeCost,
      tokens: decomposeTokens,
      percent: decomposePercent,
      color: "#1677ff",
      icon: <FileTextOutlined />,
      model: phaseMetrics.decompose?.model,
      calls: phaseMetrics.decompose?.call_count,
    },
    {
      name: "Validate",
      cost: validateCost,
      tokens: validateTokens,
      percent: validatePercent,
      color: "#52c41a",
      icon: <ThunderboltOutlined />,
      model: phaseMetrics.validate?.model,
      calls: phaseMetrics.validate?.call_count,
    },
    {
      name: "Workers",
      cost: workerCost,
      tokens: workerTokens,
      percent: workerPercent,
      color: "#faad14",
      icon: <ThunderboltOutlined />,
      calls: Object.keys(workerResults).length,
    },
  ];

  if (totalCost === 0) {
    return (
      <Card size="small" title={<><DollarOutlined /> Cost Breakdown</>}>
        <Text type="secondary">No cost data available yet</Text>
      </Card>
    );
  }

  return (
    <Card
      size="small"
      title={
        <Space>
          <DollarOutlined />
          <span>Cost Breakdown</span>
          <Text type="secondary" style={{ fontSize: 13 }}>
            Total: ${totalCost.toFixed(4)}
          </Text>
        </Space>
      }
    >
      <Space direction="vertical" style={{ width: "100%" }} size="middle">
        {/* Summary Stats */}
        <Row gutter={16}>
          <Col span={8}>
            <Statistic
              title="Total Cost"
              value={totalCost}
              precision={4}
              prefix="$"
              valueStyle={{ fontSize: 18 }}
            />
          </Col>
          <Col span={8}>
            <Statistic
              title="Total Tokens"
              value={totalTokens.toLocaleString()}
              valueStyle={{ fontSize: 18 }}
            />
          </Col>
          <Col span={8}>
            <Statistic
              title="LLM Calls"
              value={
                (phaseMetrics.decompose?.call_count ?? 0) +
                (phaseMetrics.validate?.call_count ?? 0) +
                Object.keys(workerResults).length
              }
              valueStyle={{ fontSize: 18 }}
            />
          </Col>
        </Row>

        {/* Visual Breakdown */}
        <div>
          <Text strong style={{ fontSize: 13, marginBottom: 8, display: "block" }}>
            Cost Distribution:
          </Text>
          <div
            style={{
              display: "flex",
              width: "100%",
              height: 32,
              borderRadius: 4,
              overflow: "hidden",
              border: "1px solid #333",
            }}
          >
            {phases
              .filter((p) => p.percent > 0)
              .map((phase) => (
                <div
                  key={phase.name}
                  style={{
                    width: `${phase.percent}%`,
                    background: phase.color,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    color: "#fff",
                    fontSize: 11,
                    fontWeight: 600,
                    transition: "all 0.3s ease",
                  }}
                  title={`${phase.name}: $${phase.cost.toFixed(4)} (${phase.percent.toFixed(1)}%)`}
                >
                  {phase.percent > 15 && `${phase.percent.toFixed(0)}%`}
                </div>
              ))}
          </div>
        </div>

        {/* Detailed Breakdown */}
        {phases
          .filter((p) => p.cost > 0)
          .map((phase) => (
            <div key={phase.name}>
              <Space style={{ width: "100%", justifyContent: "space-between" }}>
                <Space>
                  <div
                    style={{
                      width: 12,
                      height: 12,
                      borderRadius: 2,
                      background: phase.color,
                    }}
                  />
                  <Text strong>{phase.name}</Text>
                  {phase.icon}
                </Space>
                <Text>${phase.cost.toFixed(4)}</Text>
              </Space>
              <Progress
                percent={phase.percent}
                strokeColor={phase.color}
                showInfo={false}
                size="small"
                style={{ marginBottom: 4 }}
              />
              <div style={{ display: "flex", justifyContent: "space-between", marginTop: 4 }}>
                <Text type="secondary" style={{ fontSize: 11 }}>
                  {phase.tokens.toLocaleString()} tokens
                  {phase.calls && ` • ${phase.calls} call${phase.calls > 1 ? "s" : ""}`}
                </Text>
                {phase.model && (
                  <Text type="secondary" style={{ fontSize: 11 }}>
                    {phase.model.split("/").pop()}
                  </Text>
                )}
              </div>
            </div>
          ))}
      </Space>
    </Card>
  );
};
