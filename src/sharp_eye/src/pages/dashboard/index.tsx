import { useCustom, useList } from "@refinedev/core";
import { Card, Col, Row, Statistic, Table, Typography } from "antd";
import {
  RocketOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  DollarOutlined,
} from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import { useMemo } from "react";
import { StatusTag } from "../../components/StatusTag";
import { CostBadge } from "../../components/CostBadge";
import { DatabaseStats } from "../../components/DatabaseStats";
import { RAGStats } from "../../components/RAGStats";

const { Title } = Typography;

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();

  const { data: statsData, isLoading: statsLoading } = useCustom({
    url: "/api/stats",
    method: "get",
    queryOptions: {
      refetchInterval: 3000, // Auto-refresh stats every 3 seconds
    },
  });

  const { data: runsData, isLoading: runsLoading } = useList({
    resource: "tasks",
    pagination: { pageSize: 5 },
    sorters: [{ field: "created_at", order: "desc" }],
    queryOptions: {
      refetchInterval: 3000, // Auto-refresh tasks every 3 seconds
    },
  });

  const stats = statsData?.data as
    | {
        total_runs: number;
        successful: number;
        failed: number;
        total_cost: number;
        avg_duration: number;
      }
    | undefined;

  const runs = useMemo(() => {
    const data = runsData?.data ?? [];
    // Ensure newest tasks appear first, even during auto-refresh
    return [...data].sort((a, b) => {
      const dateA = new Date(a.created_at || 0).getTime();
      const dateB = new Date(b.created_at || 0).getTime();
      return dateB - dateA; // Descending order (newest first)
    });
  }, [runsData?.data]);

  return (
    <div>
      <Title level={4}>Dashboard</Title>

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} lg={6}>
          <Card loading={statsLoading}>
            <Statistic
              title="Total Runs"
              value={stats?.total_runs ?? 0}
              prefix={<RocketOutlined />}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card loading={statsLoading}>
            <Statistic
              title="Successful"
              value={stats?.successful ?? 0}
              prefix={<CheckCircleOutlined />}
              valueStyle={{ color: "#52c41a" }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card loading={statsLoading}>
            <Statistic
              title="Failed"
              value={stats?.failed ?? 0}
              prefix={<CloseCircleOutlined />}
              valueStyle={{ color: "#ff4d4f" }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <Card loading={statsLoading}>
            <Statistic
              title="Total Cost"
              value={stats?.total_cost ?? 0}
              prefix={<DollarOutlined />}
              precision={4}
            />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} xl={12}>
          <DatabaseStats />
        </Col>
        <Col xs={24} xl={12}>
          <RAGStats />
        </Col>
      </Row>

      <Card title="Recent Runs" style={{ marginTop: 16 }} loading={runsLoading}>
        <Table
          dataSource={runs}
          rowKey="run_id"
          pagination={false}
          size="small"
          onRow={(record) => ({
            onClick: () => navigate(`/tasks/show/${record.run_id}`, { state: { fromDashboard: true } }),
            style: { cursor: "pointer" },
          })}
          rowClassName="dashboard-table-row"
          columns={[
            {
              title: "Task",
              dataIndex: "task_description",
              ellipsis: true,
            },
            {
              title: "Status",
              dataIndex: "status",
              width: 140,
              render: (status: string) => <StatusTag status={status} />,
            },
            {
              title: "Cost",
              dataIndex: "total_cost",
              width: 120,
              render: (cost: number) => <CostBadge cost={cost} />,
            },
            {
              title: "Subtasks",
              dataIndex: "total_subtasks",
              width: 80,
              render: (total: number, record: Record<string, number>) =>
                `${record.successful_subtasks ?? 0}/${total ?? 0}`,
            },
          ]}
        />
      </Card>
    </div>
  );
};
