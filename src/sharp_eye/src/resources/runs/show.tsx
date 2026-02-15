import { useShow } from "@refinedev/core";
import { Descriptions, Table, Typography, Tag, Card } from "antd";
import { StatusTag } from "../../components/StatusTag";
import { CostBadge } from "../../components/CostBadge";
import { WaveProgress } from "../../components/WaveProgress";
import { CostBreakdown } from "../../components/CostBreakdown";

interface RunData {
  task_description: string;
  status: string;
  retry_count: number;
  waves: number[][];
  results: Record<
    number,
    {
      subtask_id: number;
      success: boolean;
      changed_files: string[];
      error: string | null;
      tokens_used: number;
      cost: number;
      duration: number;
      model?: string;
    }
  >;
  subtasks: {
    id: number;
    description: string;
    status: string;
    files: string[];
    model: string;
  }[];
  validation_errors: string[];
  phase_metrics?: Record<string, {
    tokens_used: number;
    prompt_tokens: number;
    completion_tokens: number;
    cost: number;
    model: string;
    call_count: number;
  }>;
}

export const RunShow: React.FC = () => {
  const { query } = useShow({ resource: "runs" });
  const run = query?.data?.data as RunData | undefined;
  const results = run?.results ? Object.values(run.results) : [];

  const totalCost = results.reduce((sum, r) => sum + (r.cost ?? 0), 0);
  const totalTokens = results.reduce((sum, r) => sum + (r.tokens_used ?? 0), 0);
  const totalDuration = results.reduce((sum, r) => sum + (r.duration ?? 0), 0);

  return (
    <Card variant="borderless" title="Run Details">
      <Descriptions bordered column={2} size="small">
        <Descriptions.Item label="Task" span={2}>
          {run?.task_description}
        </Descriptions.Item>
        <Descriptions.Item label="Status">
          <StatusTag status={run?.status} />
        </Descriptions.Item>
        <Descriptions.Item label="Retries">
          {run?.retry_count ?? 0}
        </Descriptions.Item>
        <Descriptions.Item label="Total Cost">
          <CostBadge cost={totalCost} />
        </Descriptions.Item>
        <Descriptions.Item label="Total Tokens">
          {totalTokens.toLocaleString()}
        </Descriptions.Item>
        <Descriptions.Item label="Total Duration">
          {totalDuration.toFixed(1)}s
        </Descriptions.Item>
        <Descriptions.Item label="Subtasks">
          {run?.subtasks?.length ?? 0}
        </Descriptions.Item>
      </Descriptions>

      {run?.waves && (
        <div style={{ marginTop: 16 }}>
          <Typography.Title level={5}>Execution Waves</Typography.Title>
          <WaveProgress waves={run.waves} results={run.results} />
        </div>
      )}

      <div style={{ marginTop: 16 }}>
        <CostBreakdown
          phaseMetrics={run?.phase_metrics}
          workerResults={run?.results}
        />
      </div>

      {results.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <Typography.Title level={5}>Worker Results</Typography.Title>
          <Table
            dataSource={results}
            rowKey="subtask_id"
            size="small"
            pagination={false}
          >
            <Table.Column title="Subtask" dataIndex="subtask_id" width={80} />
            <Table.Column
              title="Status"
              dataIndex="success"
              width={100}
              render={(ok: boolean) => (
                <Tag color={ok ? "success" : "error"}>
                  {ok ? "OK" : "FAIL"}
                </Tag>
              )}
            />
            <Table.Column
              title="Cost"
              dataIndex="cost"
              width={100}
              render={(c: number) => `$${c?.toFixed(4) ?? "—"}`}
            />
            <Table.Column
              title="Tokens"
              dataIndex="tokens_used"
              width={100}
              render={(t: number) => t?.toLocaleString() ?? "—"}
            />
            <Table.Column
              title="Duration"
              dataIndex="duration"
              width={100}
              render={(d: number) => `${d?.toFixed(1) ?? "—"}s`}
            />
            <Table.Column
              title="Files"
              dataIndex="changed_files"
              render={(files: string[]) =>
                files?.map((f) => <Tag key={f}>{f}</Tag>) ?? "—"
              }
            />
            <Table.Column
              title="Error"
              dataIndex="error"
              ellipsis
              render={(err: string | null) =>
                err ? (
                  <Typography.Text type="danger">{err}</Typography.Text>
                ) : (
                  "—"
                )
              }
            />
          </Table>
        </div>
      )}
    </Card>
  );
};
