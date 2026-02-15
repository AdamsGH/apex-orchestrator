import { Card, Space, Typography, Button, Tag, Divider, Alert, App } from "antd";
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  EditOutlined,
  ExclamationCircleOutlined,
  BlockOutlined,
} from "@ant-design/icons";
import { useState, useEffect } from "react";
import { useReviewState } from "../hooks/useReviewState";
import { SubTaskModal } from "./SubTaskModal";
import { WaveReorganizer } from "./WaveReorganizer";

const { Title, Text } = Typography;

interface ReviewPanelProps {
  runId: string;
  status: string;
  subtasks: any[];
  waves: number[][];
  onEditingChange?: (isEditing: boolean) => void;
}

export const ReviewPanel: React.FC<ReviewPanelProps> = ({
  runId,
  status,
  subtasks,
  waves,
  onEditingChange,
}) => {
  const { modal } = App.useApp();
  const [editModalVisible, setEditModalVisible] = useState(false);
  const [reorganizeModalVisible, setReorganizeModalVisible] = useState(false);
  const { approvePlan, isApproving } = useReviewState(runId);

  // Notify parent when editing state changes
  useEffect(() => {
    const isEditing = editModalVisible || reorganizeModalVisible;
    onEditingChange?.(isEditing);
  }, [editModalVisible, reorganizeModalVisible, onEditingChange]);

  // Only show panel when status is REVIEWING
  if (status !== "reviewing") {
    return null;
  }

  const handleApprove = () => {
    modal.confirm({
      title: "Approve Decomposition Plan?",
      icon: <CheckCircleOutlined />,
      content: (
        <Space direction="vertical">
          <Text>
            This will start execution with the current plan ({subtasks.length}{" "}
            subtasks, {waves.length} waves).
          </Text>
          <Text type="secondary">You won't be able to edit after approval.</Text>
        </Space>
      ),
      okText: "Yes, Start Execution",
      okType: "primary",
      cancelText: "Cancel",
      onOk: () => {
        approvePlan({ approved: true, reason: "Approved via UI" });
      },
    });
  };

  const handleReject = () => {
    modal.confirm({
      title: "Reject Decomposition Plan?",
      icon: <CloseCircleOutlined style={{ color: "#ff4d4f" }} />,
      content: (
        <Space direction="vertical">
          <Text>
            This will mark the task as FAILED. You'll need to create a new task
            to try again.
          </Text>
          <Text type="secondary">
            Consider editing the plan instead if you just need changes.
          </Text>
        </Space>
      ),
      okText: "Yes, Reject",
      okType: "danger",
      cancelText: "Cancel",
      onOk: () => {
        approvePlan({ approved: false, reason: "Rejected via UI" });
      },
    });
  };

  // Calculate validation warnings
  const warnings: string[] = [];

  // Check for large waves (potential parallelism issues)
  const largeWaves = waves.filter((w) => w.length > 5);
  if (largeWaves.length > 0) {
    warnings.push(
      `${largeWaves.length} wave(s) have >5 parallel subtasks (may be slow)`
    );
  }

  // Check for many waves (too sequential)
  if (waves.length > 10) {
    warnings.push(`${waves.length} waves is quite sequential (consider merging)`);
  }

  // Check for subtasks with many dependencies
  const complexDeps = subtasks.filter((st) => st.depends_on?.length > 3);
  if (complexDeps.length > 0) {
    warnings.push(
      `${complexDeps.length} subtask(s) have >3 dependencies (complex graph)`
    );
  }

  return (
    <Card
      style={{
        position: "absolute",
        top: 16,
        right: 16,
        width: 380,
        maxHeight: "calc(100vh - 100px)",
        overflow: "auto",
        zIndex: 10,
        boxShadow: "0 4px 12px rgba(0,0,0,0.15)",
      }}
      title={
        <Space>
          <ExclamationCircleOutlined style={{ color: "#faad14" }} />
          <span>Review Decomposition</span>
        </Space>
      }
      extra={<Tag color="orange">REVIEWING</Tag>}
    >
      <Space direction="vertical" style={{ width: "100%" }} size="middle">
        {/* Summary */}
        <div>
          <Title level={5}>Plan Summary</Title>
          <Space direction="vertical" size="small" style={{ width: "100%" }}>
            <div>
              <Text strong>Subtasks:</Text> <Text>{subtasks.length}</Text>
            </div>
            <div>
              <Text strong>Waves:</Text> <Text>{waves.length}</Text>
            </div>
            <div>
              <Text strong>Avg subtasks/wave:</Text>{" "}
              <Text>
                {waves.length > 0
                  ? (subtasks.length / waves.length).toFixed(1)
                  : 0}
              </Text>
            </div>
          </Space>
        </div>

        <Divider style={{ margin: "8px 0" }} />

        {/* Validation Warnings */}
        {warnings.length > 0 && (
          <Alert
            type="warning"
            message="Potential Issues"
            description={
              <ul style={{ margin: "8px 0 0 0", paddingLeft: 20 }}>
                {warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            }
            showIcon
            style={{ marginBottom: 8 }}
          />
        )}

        {/* Wave Breakdown */}
        <div>
          <Title level={5}>Wave Breakdown</Title>
          <Space direction="vertical" size="small" style={{ width: "100%" }}>
            {waves.map((wave, idx) => (
              <div key={idx}>
                <Text type="secondary">Wave {idx + 1}:</Text>{" "}
                <Tag>{wave.length} subtasks</Tag>
              </div>
            ))}
          </Space>
        </div>

        <Divider style={{ margin: "8px 0" }} />

        {/* Actions */}
        <Space direction="vertical" style={{ width: "100%" }} size="small">
          <Button
            icon={<EditOutlined />}
            onClick={() => setEditModalVisible(true)}
            block
          >
            Edit Plan
          </Button>

          <Button
            icon={<BlockOutlined />}
            onClick={() => setReorganizeModalVisible(true)}
            block
          >
            Reorganize Waves
          </Button>

          <Button
            type="primary"
            icon={<CheckCircleOutlined />}
            onClick={handleApprove}
            loading={isApproving}
            block
            size="large"
          >
            Approve & Execute
          </Button>

          <Button
            danger
            icon={<CloseCircleOutlined />}
            onClick={handleReject}
            loading={isApproving}
            block
          >
            Reject Plan
          </Button>
        </Space>

        {/* Instructions */}
        <Alert
          type="info"
          message="Review the decomposition plan before execution. You can approve to continue or reject to stop."
          showIcon
          closable
        />
      </Space>

      {/* Edit Modal */}
      <SubTaskModal
        visible={editModalVisible}
        onClose={() => setEditModalVisible(false)}
        runId={runId}
        subtasks={subtasks}
        waves={waves}
        onSave={async (updatedSubtasks, updatedWaves) => {
          // Handle save - the mutations will be called by useReviewState
          console.log("SubTaskModal save called with:", {
            subtasksCount: updatedSubtasks.length,
            wavesCount: updatedWaves.length,
          });
        }}
      />

      {/* Wave Reorganizer Modal */}
      <WaveReorganizer
        visible={reorganizeModalVisible}
        onClose={() => setReorganizeModalVisible(false)}
        taskId={runId}
        subtasks={subtasks}
        waves={waves}
      />
    </Card>
  );
};
