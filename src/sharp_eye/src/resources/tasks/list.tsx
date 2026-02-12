import { useList, useNavigation } from "@refinedev/core";
import { List } from "@refinedev/antd";
import { Table, Button } from "antd";
import { PlusOutlined } from "@ant-design/icons";
import { StatusTag } from "../../components/StatusTag";
import { CostBadge } from "../../components/CostBadge";

export const TaskList: React.FC = () => {
  const { create } = useNavigation();

  const { data, isLoading } = useList({
    resource: "runs",
    sorters: [{ field: "created_at", order: "desc" }],
  });

  const runs = data?.data ?? [];

  return (
    <List
      headerButtons={
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => create("tasks")}
        >
          New Task
        </Button>
      }
    >
      <Table dataSource={runs} rowKey="task_description" loading={isLoading} size="small">
        <Table.Column
          title="Description"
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
        />
        <Table.Column
          title="Subtasks"
          dataIndex="total_subtasks"
          width={100}
          render={(total: number, record: Record<string, number>) =>
            `${record.successful_subtasks ?? 0}/${total ?? 0}`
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
