import { useCustom } from "@refinedev/core";
import { Card, Col, Row, Statistic, Button, Modal, Radio, InputNumber, Space, Table, Tag, Input, App } from "antd";
import {
  DatabaseOutlined,
  FileOutlined,
  FolderOpenOutlined,
  SaveOutlined,
  DeleteOutlined,
  EyeOutlined,
} from "@ant-design/icons";
import { useState } from "react";

export const DatabaseStats: React.FC = () => {
  const { message } = App.useApp();
  const [cleanupModalVisible, setCleanupModalVisible] = useState(false);
  const [detailsModalVisible, setDetailsModalVisible] = useState(false);
  const [cleanupStrategy, setCleanupStrategy] = useState<"keep_final_only" | "keep_last_n" | "delete_all">("keep_final_only");
  const [keepCount, setKeepCount] = useState(3);
  const [cleaning, setCleaning] = useState(false);
  const [confirmText, setConfirmText] = useState("");

  const { data: dbStatsData, isLoading: dbStatsLoading, refetch } = useCustom({
    url: "/api/database/stats",
    method: "get",
    queryOptions: {
      refetchInterval: 5000, // Auto-refresh every 5 seconds
    },
  });

  const { data: dbDetailsData, isLoading: dbDetailsLoading, refetch: refetchDetails } = useCustom({
    url: "/api/database/details",
    method: "get",
    queryOptions: {
      enabled: detailsModalVisible, // Only fetch when modal is open
    },
  });

  const dbStats = dbStatsData?.data as
    | {
        db_path: string;
        db_size_bytes: number;
        db_size_mb: number;
        checkpoint_count: number;
        thread_count: number;
        write_count: number;
      }
    | undefined;

  const dbDetails = dbDetailsData?.data as
    | {
        threads: Array<{
          thread_id: string;
          checkpoint_count: number;
          latest_checkpoint_id: string;
          status: string | null;
          task_description: string | null;
        }>;
      }
    | undefined;

  const handleCleanup = async () => {
    // Validate delete_all confirmation
    if (cleanupStrategy === "delete_all" && confirmText !== "DELETE") {
      message.error("You must type DELETE to confirm full database reset");
      return;
    }

    setCleaning(true);
    try {
      const response = await fetch("/api/database/cleanup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ strategy: cleanupStrategy, keep_count: keepCount }),
      });

      if (!response.ok) {
        throw new Error("Cleanup failed");
      }

      const result = await response.json();
      message.success(
        `Cleanup successful! Deleted ${result.checkpoints_deleted} checkpoints, freed ${result.size_freed_mb} MB`
      );
      setCleanupModalVisible(false);
      setConfirmText(""); // Reset confirmation text
      refetch(); // Refresh stats
    } catch (error) {
      message.error("Cleanup failed: " + (error as Error).message);
    } finally {
      setCleaning(false);
    }
  };

  return (
    <>
      <Card
        title={
          <span>
            <DatabaseOutlined style={{ marginRight: 8 }} />
            Database Statistics
          </span>
        }
        extra={
          <Space>
            <Button
              icon={<EyeOutlined />}
              onClick={() => {
                setDetailsModalVisible(true);
                refetchDetails();
              }}
              size="small"
            >
              View Details
            </Button>
            <Button
              icon={<DeleteOutlined />}
              onClick={() => setCleanupModalVisible(true)}
              danger
              size="small"
            >
              Cleanup
            </Button>
          </Space>
        }
        loading={dbStatsLoading}
      >
        <Row gutter={[16, 16]}>
          <Col xs={24} sm={8}>
            <Statistic
              title="Database Size"
              value={dbStats?.db_size_mb ?? 0}
              suffix="MB"
              prefix={<DatabaseOutlined />}
              valueStyle={{
                color: (dbStats?.db_size_mb ?? 0) > 100 ? "#ff4d4f" : "#52c41a",
              }}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={8}>
            <Statistic
              title="Checkpoints"
              value={dbStats?.checkpoint_count ?? 0}
              prefix={<SaveOutlined />}
              valueStyle={{
                color: (dbStats?.checkpoint_count ?? 0) > 100 ? "#faad14" : "#1890ff",
              }}
              style={{ textAlign: "center" }}
            />
          </Col>
          <Col xs={24} sm={8}>
            <Statistic
              title="Threads"
              value={dbStats?.thread_count ?? 0}
              prefix={<FolderOpenOutlined />}
              style={{ textAlign: "center" }}
            />
          </Col>
        </Row>
      </Card>

      <Modal
        title="Database Details"
        open={detailsModalVisible}
        onCancel={() => setDetailsModalVisible(false)}
        footer={null}
        width={900}
      >
        <Table
          dataSource={dbDetails?.threads ?? []}
          rowKey="thread_id"
          loading={dbDetailsLoading}
          pagination={false}
          size="small"
          scroll={{ y: 400 }}
          columns={[
            {
              title: "Thread ID",
              dataIndex: "thread_id",
              width: 280,
              ellipsis: true,
              render: (id: string) => (
                <code style={{ fontSize: "11px" }}>{id}</code>
              ),
            },
            {
              title: "Task",
              dataIndex: "task_description",
              ellipsis: true,
              render: (desc: string | null) => desc || <span style={{ color: "#666" }}>-</span>,
            },
            {
              title: "Status",
              dataIndex: "status",
              width: 120,
              render: (status: string | null) => {
                if (!status) return <span style={{ color: "#666" }}>-</span>;

                const statusColors: Record<string, string> = {
                  ANALYZING: "#1890ff",
                  DECOMPOSING: "#722ed1",
                  REVIEWING: "#faad14",
                  EXECUTING: "#13c2c2",
                  VALIDATING: "#52c41a",
                  COMMITTING: "#eb2f96",
                  DONE: "#52c41a",
                  FAILED: "#ff4d4f",
                };

                const statusName = status.replace("TaskStatus.", "");
                return <Tag color={statusColors[statusName] || "default"}>{statusName}</Tag>;
              },
            },
            {
              title: "Checkpoints",
              dataIndex: "checkpoint_count",
              width: 100,
              render: (count: number) => (
                <span style={{ color: count > 10 ? "#faad14" : "#1890ff" }}>
                  {count}
                </span>
              ),
            },
          ]}
        />

        <div style={{ marginTop: 16, padding: "12px", background: "#1f1f1f", borderRadius: 4 }}>
          <p style={{ margin: 0, fontSize: 12, color: "#999" }}>
            💡 Tip: Threads with many checkpoints may benefit from cleanup. Use "Cleanup" to reduce database size.
          </p>
        </div>
      </Modal>

      <Modal
        title="Database Cleanup"
        open={cleanupModalVisible}
        onCancel={() => {
          setCleanupModalVisible(false);
          setConfirmText("");
        }}
        onOk={handleCleanup}
        confirmLoading={cleaning}
        okText="Run Cleanup"
        okButtonProps={{ danger: true }}
      >
        <Space direction="vertical" style={{ width: "100%" }}>
          <p>Choose a cleanup strategy:</p>
          <Radio.Group
            value={cleanupStrategy}
            onChange={(e) => setCleanupStrategy(e.target.value)}
          >
            <Space direction="vertical">
              <Radio value="keep_final_only">
                Keep only final checkpoint per task (recommended)
              </Radio>
              <Radio value="keep_last_n">
                Keep last N checkpoints per task
                {cleanupStrategy === "keep_last_n" && (
                  <InputNumber
                    min={1}
                    max={10}
                    value={keepCount}
                    onChange={(val) => setKeepCount(val ?? 3)}
                    style={{ marginLeft: 8 }}
                  />
                )}
              </Radio>
              <Radio value="delete_all">
                Delete all checkpoints and tasks
              </Radio>
            </Space>
          </Radio.Group>

          {cleanupStrategy === "delete_all" && (
            <div style={{ marginTop: 16 }}>
              <p style={{ marginBottom: 8, fontWeight: "bold" }}>
                Type DELETE to confirm:
              </p>
              <Input
                value={confirmText}
                onChange={(e) => setConfirmText(e.target.value)}
                placeholder="DELETE"
                style={{ width: "100%" }}
              />
            </div>
          )}

          <p style={{ marginTop: 16, color: cleanupStrategy === "delete_all" ? "#ff4d4f" : "#faad14" }}>
            {cleanupStrategy === "delete_all"
              ? "⚠️ WARNING: This will permanently delete ALL tasks, checkpoints, and history. This cannot be undone."
              : "⚠️ Warning: This operation cannot be undone. Tasks in REVIEWING state will lose their history."
            }
          </p>

          <p style={{ marginTop: 8 }}>
            Current database: <strong>{dbStats?.db_size_mb ?? 0} MB</strong> with{" "}
            <strong>{dbStats?.checkpoint_count ?? 0}</strong> checkpoints
          </p>
        </Space>
      </Modal>
    </>
  );
};
