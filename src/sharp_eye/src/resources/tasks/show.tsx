import { useShow, useDelete } from "@refinedev/core";
import { Show } from "@refinedev/antd";
import { Descriptions, Tabs, Button, Typography, Popconfirm, App } from "antd";
import { StopOutlined } from "@ant-design/icons";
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
  const { message } = App.useApp();
  const { query } = useShow({
    resource: "tasks",
    queryOptions: {
      refetchInterval: 1000, // Auto-refresh every second while viewing
    },
  });
  const { mutate: deleteTask } = useDelete();

  const task = query?.data?.data as TaskData | undefined;
  const isRunning = task?.status && !["done", "failed"].includes(task.status);

  const handleCancel = () => {
    if (!task?.run_id) return;

    deleteTask(
      {
        resource: "tasks",
        id: task.run_id,
      },
      {
        onSuccess: () => {
          message.success("Task cancellation requested");
        },
        onError: () => {
          message.error("Failed to cancel task");
        },
      }
    );
  };

  return (
    <Show
      headerButtons={({ defaultButtons }) => (
        <>
          {defaultButtons}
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
        </>
      )}
    >
      <Descriptions bordered column={2} size="small">
        <Descriptions.Item label="Run ID">
          <Typography.Text copyable>{task?.run_id}</Typography.Text>
        </Descriptions.Item>
        <Descriptions.Item label="Status">
          <StatusTag status={task?.status} />
        </Descriptions.Item>
        <Descriptions.Item label="Description" span={2}>
          {task?.task_description}
        </Descriptions.Item>
        <Descriptions.Item label="Retries">
          {task?.retry_count ?? 0}
        </Descriptions.Item>
        <Descriptions.Item label="Subtasks">
          {task?.subtasks?.length ?? 0}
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
            label: "Subtasks",
            children: (
              <div>
                {task?.subtasks?.map((st) => (
                  <Descriptions
                    key={st.id}
                    bordered
                    size="small"
                    column={2}
                    style={{ marginBottom: 8 }}
                  >
                    <Descriptions.Item label="ID">{st.id}</Descriptions.Item>
                    <Descriptions.Item label="Status">
                      <StatusTag status={st.status} />
                    </Descriptions.Item>
                    <Descriptions.Item label="Description" span={2}>
                      {st.description}
                    </Descriptions.Item>
                    <Descriptions.Item label="Model">{st.model}</Descriptions.Item>
                    <Descriptions.Item label="Files">
                      {st.files?.join(", ") || "—"}
                    </Descriptions.Item>
                  </Descriptions>
                ))}
                {(!task?.subtasks || task.subtasks.length === 0) && (
                  <Typography.Text type="secondary">
                    No subtasks yet
                  </Typography.Text>
                )}
              </div>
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
    </Show>
  );
};
