import { useShow, useUpdate } from "@refinedev/core";
import { Descriptions, Tabs, Button, Typography, Popconfirm, App, Tooltip, Card, Row, Col, Statistic, Tag, Space, theme } from "antd";
import { StopOutlined, RedoOutlined, DollarOutlined, ClockCircleOutlined, CodeOutlined, ThunderboltOutlined, ArrowLeftOutlined } from "@ant-design/icons";
import { useNavigate, useLocation } from "react-router-dom";
import { useEffect, useMemo } from "react";
import { StatusTag } from "../../components/StatusTag";
import { CostBadge } from "../../components/CostBadge";
import { WaveProgress } from "../../components/WaveProgress";
import { LiveLogStream } from "../../components/LiveLogStream";
import { CostBreakdown } from "../../components/CostBreakdown";

interface TaskData {
  run_id: string;
  task_description: string;
  status: string;
  retry_count: number;
  waves: number[][];
  results: Record<number, {
    success: boolean;
    tokens_used?: number;
    cost?: number;
    model?: string;
    duration?: number;
    call_count?: number;
  }>;
  subtasks: {
    id: number;
    description: string;
    status: string;
    files: string[];
    model: string;
  }[];
  validation_errors: string[];
  messages: string[];
  phase_metrics?: Record<string, {
    tokens_used: number;
    prompt_tokens: number;
    completion_tokens: number;
    cost: number;
    model: string;
    call_count: number;
  }>;
}

export const TaskShow: React.FC = () => {
  const { token } = theme.useToken();
  const { message } = App.useApp();
  const navigate = useNavigate();
  const location = useLocation();
  const { query } = useShow({
    resource: "tasks",
    queryOptions: {
      refetchInterval: 1000, // Auto-refresh every second while viewing
    },
  });
  const { mutate: updateTask } = useUpdate();

  const task = query?.data?.data as TaskData | undefined;
  const isRunning = task?.status && !["done", "failed", "canceled"].includes(task.status);

  // Auto-navigate to graph when task status is REVIEWING - only from dashboard
  useEffect(() => {
    const fromDashboard = location.state?.fromDashboard === true;
    if (task?.status === "reviewing" && task?.run_id && fromDashboard) {
      navigate(`/graph/${task.run_id}`);
    }
  }, [task?.status, task?.run_id, navigate, location.state]);

  // Compute totals
  const totals = useMemo(() => {
    if (!task) return { cost: 0, tokens: 0, duration: 0, calls: 0 };

    let cost = 0;
    let tokens = 0;
    let duration = 0;
    let calls = 0;

    // Worker results
    if (task.results) {
      Object.values(task.results).forEach((r) => {
        cost += r.cost ?? 0;
        tokens += r.tokens_used ?? 0;
        duration = Math.max(duration, r.duration ?? 0);
        calls += r.call_count ?? 0;
      });
    }

    // Phase metrics
    if (task.phase_metrics) {
      Object.values(task.phase_metrics).forEach((m) => {
        cost += m.cost ?? 0;
        tokens += m.tokens_used ?? 0;
        calls += m.call_count ?? 0;
      });
    }

    return { cost, tokens, duration, calls };
  }, [task]);

  const handleCancel = () => {
    if (!task?.run_id) return;

    updateTask(
      {
        resource: "tasks",
        id: task.run_id,
        values: { status: "canceled" },
      },
      {
        onSuccess: () => {
          message.success("Task canceled successfully");
        },
        onError: () => {
          message.error("Failed to cancel task");
        },
      }
    );
  };

  const handleRetry = async () => {
    if (!task?.task_description) return;

    try {
      const response = await fetch("/api/tasks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          description: task.task_description,
        }),
      });

      if (!response.ok) {
        throw new Error("Failed to create retry task");
      }

      const newTask = await response.json();
      message.success(`Retry task created: ${newTask.run_id}`);
      navigate(`/tasks/show/${newTask.run_id}`);
    } catch (error) {
      message.error("Failed to create retry task");
      console.error("Retry error:", error);
    }
  };

  const completedCount = task?.subtasks?.filter(
    (st) => task?.results?.[st.id]?.success
  ).length ?? 0;
  const totalCount = task?.subtasks?.length ?? 0;

  return (
    <Card
      variant="borderless"
      title={
        <Space>
          <Button
            type="text"
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate("/tasks")}
          />
          <span>Task Details</span>
        </Space>
      }
      extra={
        <Space>
          {isRunning && (
            <Popconfirm
              title="Cancel this task?"
              description="This will request cancellation. The task may not stop immediately."
              onConfirm={handleCancel}
              okText="Yes"
              cancelText="No"
            >
              <Button danger icon={<StopOutlined />}>
                Cancel Task
              </Button>
            </Popconfirm>
          )}
          {!isRunning && task?.status && (
            <Button
              type="primary"
              icon={<RedoOutlined />}
              onClick={handleRetry}
            >
              Retry
            </Button>
          )}
        </Space>
      }
    >
      {/* Summary stats row */}
      <Row gutter={16} style={{ marginBottom: 16 }}>
        <Col span={6}>
          <Card size="small" variant="borderless" style={{ background: token.colorBgContainer }}>
            <Statistic
              title="Status"
              valueRender={() => <StatusTag status={task?.status} />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" variant="borderless" style={{ background: token.colorBgContainer }}>
            <Statistic
              title="Total Cost"
              value={totals.cost}
              precision={4}
              prefix={<DollarOutlined />}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" variant="borderless" style={{ background: token.colorBgContainer }}>
            <Statistic
              title="Tokens"
              value={totals.tokens}
              prefix={<ThunderboltOutlined />}
              formatter={(val) => Number(val).toLocaleString()}
            />
          </Card>
        </Col>
        <Col span={6}>
          <Card size="small" variant="borderless" style={{ background: token.colorBgContainer }}>
            <Statistic
              title="Subtasks"
              value={completedCount}
              suffix={`/ ${totalCount}`}
              prefix={<CodeOutlined />}
            />
          </Card>
        </Col>
      </Row>

      <Descriptions bordered column={2} size="small">
        <Descriptions.Item label="Run ID">
          <Typography.Text copyable>{task?.run_id}</Typography.Text>
        </Descriptions.Item>
        <Descriptions.Item label="Retries">
          {task?.retry_count ?? 0}
        </Descriptions.Item>
        <Descriptions.Item label="Description" span={2}>
          {task?.task_description}
        </Descriptions.Item>
      </Descriptions>

      <Tabs
        style={{ marginTop: 16 }}
        items={[
          {
            key: "waves",
            label: "Execution",
            children: (
              <WaveProgress
                waves={task?.waves}
                results={task?.results}
                currentWave={
                  isRunning
                    ? task?.waves?.findIndex((wave) =>
                        wave.some((id) => !task?.results?.[id])
                      )
                    : undefined
                }
              />
            ),
          },
          {
            key: "subtasks",
            label: `Subtasks (${totalCount})`,
            children: (
              <Row gutter={[12, 12]}>
                {task?.subtasks?.map((st) => {
                  const result = task?.results?.[st.id];
                  const actualModel = result?.model || st.model;
                  const displayModel = actualModel.includes("/")
                    ? actualModel.split("/").pop()
                    : actualModel;
                  const isSuccess = result?.success === true;
                  const isFailed = result?.success === false;

                  return (
                    <Col key={st.id} xs={24} lg={12}>
                      <Card
                        size="small"
                        style={{
                          borderLeft: `3px solid ${
                            isSuccess ? "#52c41a" : isFailed ? "#ff4d4f" : "#d9d9d9"
                          }`,
                        }}
                        title={
                          <Space>
                            <Tag style={{ margin: 0 }}>#{st.id}</Tag>
                            <StatusTag status={st.status} />
                            {result?.cost != null && <CostBadge cost={result.cost} />}
                          </Space>
                        }
                        extra={
                          <Tooltip title={actualModel}>
                            <Tag color="blue">{displayModel}</Tag>
                          </Tooltip>
                        }
                      >
                        <Typography.Paragraph
                          style={{ marginBottom: 8, fontSize: 13 }}
                          ellipsis={{ rows: 2, expandable: true }}
                        >
                          {st.description}
                        </Typography.Paragraph>

                        {(st.files?.length > 0 || result) && (
                          <Space direction="vertical" size={4} style={{ width: "100%" }}>
                            {st.files?.length > 0 && (
                              <div>
                                <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                  Files:{" "}
                                </Typography.Text>
                                {st.files.map((f) => (
                                  <Tag key={f} style={{ fontSize: 11, marginBottom: 2 }}>{f}</Tag>
                                ))}
                              </div>
                            )}
                            {result && (
                              <Space size="middle" style={{ fontSize: 12 }}>
                                {result.tokens_used != null && (
                                  <Typography.Text type="secondary">
                                    <ThunderboltOutlined /> {result.tokens_used.toLocaleString()} tokens
                                  </Typography.Text>
                                )}
                                {result.duration != null && (
                                  <Typography.Text type="secondary">
                                    <ClockCircleOutlined /> {result.duration.toFixed(1)}s
                                  </Typography.Text>
                                )}
                              </Space>
                            )}
                          </Space>
                        )}
                      </Card>
                    </Col>
                  );
                })}
                {(!task?.subtasks || task.subtasks.length === 0) && (
                  <Col span={24}>
                    <Typography.Text type="secondary">
                      No subtasks yet
                    </Typography.Text>
                  </Col>
                )}
              </Row>
            ),
          },
          {
            key: "cost",
            label: "Cost Analysis",
            children: (
              <CostBreakdown
                phaseMetrics={task?.phase_metrics}
                workerResults={task?.results}
              />
            ),
          },
          {
            key: "logs",
            label: "Logs",
            children: <LiveLogStream runId={task?.run_id} />,
          },
          {
            key: "graph",
            label: "Graph",
            children: (
              <Button
                type="link"
                href={`/graph/${task?.run_id}`}
              >
                Open in Graph Editor
              </Button>
            ),
          },
          {
            key: "errors",
            label: `Errors (${task?.validation_errors?.length ?? 0})`,
            children: (
              <pre style={{ fontFamily: "monospace", fontSize: 12 }}>
                {task?.validation_errors?.length
                  ? task.validation_errors.join("\n")
                  : "No errors"}
              </pre>
            ),
          },
        ]}
      />
    </Card>
  );
};
