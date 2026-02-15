import { useCustom, useCustomMutation } from "@refinedev/core";
import { Card, Statistic, Row, Col, Button, Tag, App, Spin, Modal, Table, Space } from "antd";
import { DatabaseOutlined, ReloadOutlined, CheckCircleOutlined, EyeOutlined } from "@ant-design/icons";
import { useState } from "react";

export const RAGStats: React.FC = () => {
  const { message } = App.useApp();
  const [detailsModalVisible, setDetailsModalVisible] = useState(false);

  const { data, isLoading, refetch } = useCustom({
    url: "/api/rag/stats",
    method: "get",
    queryOptions: {
      refetchInterval: 10000, // Refresh every 10s
    },
  });

  const { mutate: reindex, isLoading: isReindexing } = useCustomMutation();

  const stats = data?.data;

  const handleReindex = () => {
    reindex(
      {
        url: "/api/rag/reindex",
        method: "post",
        values: {},
      },
      {
        onSuccess: () => {
          message.success("Reindexing started in background");
          setTimeout(() => refetch(), 5000); // Refresh after 5s
        },
        onError: (error: any) => {
          message.error(error?.message || "Failed to start reindexing");
        },
      }
    );
  };

  if (isLoading) {
    return (
      <Card title="RAG Statistics">
        <div style={{ textAlign: "center", padding: 40 }}>
          <Spin />
        </div>
      </Card>
    );
  }

  const totalPoints = stats?.total_points || 0;
  const codePoints = stats?.collections?.code?.points_count || 0;
  const docsPoints = stats?.collections?.docs?.points_count || 0;
  const historyPoints = stats?.collections?.history?.points_count || 0;

  // Health status
  const isHealthy =
    stats?.collections?.code?.status === "green" &&
    stats?.collections?.docs?.status === "green" &&
    stats?.collections?.history?.status === "green";

  // Prepare table data for details modal
  const collectionDetails = [
    {
      key: "code",
      name: "Code (Python + TS)",
      points: codePoints,
      vectors: stats?.collections?.code?.vectors_count || 0,
      indexed: stats?.collections?.code?.indexed_vectors_count || 0,
      status: stats?.collections?.code?.status || "unknown",
      color: "blue",
    },
    {
      key: "docs",
      name: "Documentation",
      points: docsPoints,
      vectors: stats?.collections?.docs?.vectors_count || 0,
      indexed: stats?.collections?.docs?.indexed_vectors_count || 0,
      status: stats?.collections?.docs?.status || "unknown",
      color: "cyan",
    },
    {
      key: "history",
      name: "History",
      points: historyPoints,
      vectors: stats?.collections?.history?.vectors_count || 0,
      indexed: stats?.collections?.history?.indexed_vectors_count || 0,
      status: stats?.collections?.history?.status || "unknown",
      color: "purple",
    },
  ];

  return (
    <>
      <Card
        title={
          <span>
            <DatabaseOutlined style={{ marginRight: 8 }} />
            RAG Statistics
          </span>
        }
        extra={
          <Space>
            {isHealthy ? (
              <Tag color="green" icon={<CheckCircleOutlined />}>
                Healthy
              </Tag>
            ) : (
              <Tag color="red">Unhealthy</Tag>
            )}
            <Button
              icon={<EyeOutlined />}
              onClick={() => setDetailsModalVisible(true)}
              size="small"
            >
              View Details
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={handleReindex}
              loading={isReindexing}
              size="small"
            >
              Reindex
            </Button>
          </Space>
        }
        loading={isLoading}
      >
        <Row gutter={[16, 16]}>
          <Col xs={24} sm={6}>
            <Statistic
              title="Total Vectors"
              value={totalPoints}
              prefix={<DatabaseOutlined />}
              valueStyle={{ color: totalPoints > 0 ? "#52c41a" : "#ff4d4f" }}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={6}>
            <Statistic
              title="Code (Python + TS)"
              value={codePoints}
              suffix={<Tag color="blue">vectors</Tag>}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={6}>
            <Statistic
              title="Documentation"
              value={docsPoints}
              suffix={<Tag color="cyan">vectors</Tag>}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={6}>
            <Statistic
              title="History"
              value={historyPoints}
              suffix={<Tag color="purple">vectors</Tag>}
              style={{ textAlign: "center" }}
            />
          </Col>
        </Row>
      </Card>

      <Modal
        title="RAG Collection Details"
        open={detailsModalVisible}
        onCancel={() => setDetailsModalVisible(false)}
        footer={null}
        width={900}
      >
        <Table
          dataSource={collectionDetails}
          rowKey="key"
          pagination={false}
          size="small"
          columns={[
            {
              title: "Collection",
              dataIndex: "name",
              width: 200,
              render: (name: string, record) => (
                <span>
                  <Tag color={record.color}>{record.key}</Tag> {name}
                </span>
              ),
            },
            {
              title: "Points",
              dataIndex: "points",
              width: 120,
              render: (points: number) => (
                <span style={{ color: points > 0 ? "#52c41a" : "#999" }}>
                  {points.toLocaleString()}
                </span>
              ),
            },
            {
              title: "Vectors",
              dataIndex: "vectors",
              width: 120,
              render: (vectors: number) => vectors.toLocaleString(),
            },
            {
              title: "Indexed",
              dataIndex: "indexed",
              width: 120,
              render: (indexed: number) => indexed.toLocaleString(),
            },
            {
              title: "Status",
              dataIndex: "status",
              width: 120,
              render: (status: string) => {
                const statusColors: Record<string, string> = {
                  green: "#52c41a",
                  yellow: "#faad14",
                  red: "#ff4d4f",
                  missing: "#999",
                  unknown: "#999",
                };
                return (
                  <Tag color={statusColors[status] || "default"}>
                    {status.toUpperCase()}
                  </Tag>
                );
              },
            },
          ]}
        />

        <div style={{ marginTop: 16, padding: "12px", background: "#1f1f1f", borderRadius: 4 }}>
          <p style={{ margin: 0, fontSize: 12, color: "#999" }}>
            <strong>Model:</strong> <code>{stats?.embedding_model || "N/A"}</code>
          </p>
          <p style={{ margin: "8px 0 0 0", fontSize: 12, color: "#999" }}>
            <strong>Dimension:</strong> {stats?.vector_dimension || 0}d
          </p>
          <p style={{ margin: "8px 0 0 0", fontSize: 12, color: "#999" }}>
            💡 Tip: Use "Reindex" to update vectors after code changes. Indexing runs in background.
          </p>
        </div>
      </Modal>
    </>
  );
};
