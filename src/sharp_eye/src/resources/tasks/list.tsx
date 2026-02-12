import { useList, useNavigation } from "@refinedev/core";
import { List, ShowButton } from "@refinedev/antd";
import { Table, Button, Space, Tag } from "antd";
import { PlusOutlined, EyeOutlined, ReloadOutlined } from "@ant-design/icons";
import { StatusTag } from "../../components/StatusTag";
import { CostBadge } from "../../components/CostBadge";

export const TaskList: React.FC = () => {
  const { create } = useNavigation();

  const { data, isLoading, refetch } = useList({
    resource: "tasks",
    queryOptions: {
      refetchInterval: 2000, // Auto-refresh every 2 seconds
    },
  });

  const tasks = data?.data ?? [];

  return (
    <List
      headerButtons={
        <>
          <Button
            icon={<ReloadOutlined />}
            onClick={() => refetch()}
          >
            Refresh
          </Button>
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => create("tasks")}
          >
            New Task
          </Button>
        </>
      }
    >
      <Table
        dataSource={tasks}
        rowKey="run_id"
        loading={isLoading}
        size="small"
        pagination={{
          pageSize: 10,
          showSizeChanger: true,
          showTotal: (total) => `Total ${total} tasks`,
        }}
      >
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
          title="Progress"
          dataIndex="total_subtasks"
          width={120}
          render={(total: number, record: Record<string, any>) => {
            const successful = record.successful_subtasks ?? 0;
            const percent = total > 0 ? Math.round((successful / total) * 100) : 0;
            const color = percent === 100 ? "success" : percent > 0 ? "processing" : "default";
            return (
              <Tag color={color}>
                {successful}/{total} ({percent}%)
              </Tag>
            );
          }}
        />
        <Table.Column
          title="Cost"
          dataIndex="total_cost"
          width={100}
          render={(cost: number) => <CostBadge cost={cost} />}
        />
        <Table.Column
          title="Retries"
          dataIndex="retry_count"
          width={80}
        />
        <Table.Column
          title="Actions"
          width={100}
          render={(_, record: Record<string, any>) => (
            <Space>
              <ShowButton
                hideText
                size="small"
                recordItemId={record.run_id}
                resource="tasks"
                icon={<EyeOutlined />}
              />
            </Space>
          )}
        />
      </Table>
    </List>
  );
};
