import { useList } from "@refinedev/core";
import { List } from "@refinedev/antd";
import { Table, Tag } from "antd";
import { StatusTag } from "../../components/StatusTag";
import { CostBadge } from "../../components/CostBadge";

export const RunList: React.FC = () => {
  const { data, isLoading } = useList({
    resource: "runs",
    sorters: [{ field: "created_at", order: "desc" }],
  });

  const runs = data?.data ?? [];

  return (
    <List>
      <Table
        dataSource={runs}
        rowKey="task_description"
        loading={isLoading}
        size="small"
      >
        <Table.Column
          title="Task"
          dataIndex="task_description"
          ellipsis
        />
        <Table.Column
          title="Status"
          dataIndex="status"
          width={140}
          render={(status: string) => <StatusTag status={status} />}
        />
        <Table.Column
          title="Cost"
          dataIndex="total_cost"
          width={120}
          render={(cost: number) => <CostBadge cost={cost} />}
          sorter={(a: { total_cost: number }, b: { total_cost: number }) =>
            (a.total_cost ?? 0) - (b.total_cost ?? 0)
          }
        />
        <Table.Column
          title="Subtasks"
          dataIndex="total_subtasks"
          width={100}
          render={(total: number, record: { successful_subtasks: number }) => (
            <Tag>
              {record.successful_subtasks ?? 0}/{total ?? 0}
            </Tag>
          )}
        />
        <Table.Column
          title="Duration"
          dataIndex="avg_duration"
          width={100}
          render={(d: number) => (d ? `${d.toFixed(1)}s` : "—")}
          sorter={(a: { avg_duration: number }, b: { avg_duration: number }) =>
            (a.avg_duration ?? 0) - (b.avg_duration ?? 0)
          }
        />
        <Table.Column
          title="Retries"
          dataIndex="retry_count"
          width={80}
        />
      </Table>
    </List>
  );
};
