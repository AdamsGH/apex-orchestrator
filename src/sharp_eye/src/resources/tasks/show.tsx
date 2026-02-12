import { useShow } from "@refinedev/core";
import { Show } from "@refinedev/antd";
import { Descriptions, Tabs, Button, Typography } from "antd";
import { StatusTag } from "../../components/StatusTag";
import { CostBadge } from "../../components/CostBadge";
import { WaveProgress } from "../../components/WaveProgress";
import { LiveLogStream } from "../../components/LiveLogStream";

interface TaskData {
  run_id: string;
  task_description: string;
  status: string;
  retry_count: number;
  waves: number[][];
  results: Record<number, { success: boolean }>;
  subtasks: {
    id: number;
    description: string;
    status: string;
    files: string[];
    model: string;
  }[];
  validation_errors: string[];
  messages: string[];
}

export const TaskShow: React.FC = () => {
  const { query } = useShow({ resource: "tasks" });
  const task = query?.data?.data as TaskData | undefined;
  const isRunning = task?.status && !["done", "failed"].includes(task.status);

  return (
    <Show>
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
