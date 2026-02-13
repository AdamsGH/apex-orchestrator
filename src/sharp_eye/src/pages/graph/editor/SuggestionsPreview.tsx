import { Modal, List, Button, Tag, Space, Typography, Statistic, Row, Col, Divider } from "antd";
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  ThunderboltOutlined,
  SplitCellsOutlined,
  MergeCellsOutlined,
  BugOutlined,
} from "@ant-design/icons";

const { Text, Title } = Typography;

export interface SuggestedChanges {
  subtask_updates: any[];
  new_subtasks: any[];
  delete_subtask_ids: number[];
  new_waves?: number[][];
}

export interface Suggestion {
  type: "fix_deps" | "optimize_waves" | "split_subtask" | "merge_subtasks";
  description: string;
  confidence: number;
  changes: SuggestedChanges;
}

export interface SuggestionsResponse {
  suggestions: Suggestion[];
  current_score: number;
  optimized_score: number;
}

interface SuggestionsPreviewProps {
  visible: boolean;
  suggestions: SuggestionsResponse | null;
  onClose: () => void;
  onApply: (suggestion: Suggestion) => void;
  onApplyAll: () => void;
}

const SUGGESTION_TYPE_CONFIG = {
  fix_deps: {
    icon: <BugOutlined />,
    color: "red",
    label: "Fix Dependencies",
  },
  optimize_waves: {
    icon: <ThunderboltOutlined />,
    color: "blue",
    label: "Optimize Waves",
  },
  split_subtask: {
    icon: <SplitCellsOutlined />,
    color: "orange",
    label: "Split Subtask",
  },
  merge_subtasks: {
    icon: <MergeCellsOutlined />,
    color: "green",
    label: "Merge Subtasks",
  },
};

export const SuggestionsPreview: React.FC<SuggestionsPreviewProps> = ({
  visible,
  suggestions,
  onClose,
  onApply,
  onApplyAll,
}) => {
  if (!suggestions) return null;

  const { suggestions: suggestionList, current_score, optimized_score } = suggestions;
  const hasImprovements = optimized_score > current_score;
  const improvement = hasImprovements
    ? ((optimized_score - current_score) / current_score) * 100
    : 0;

  const getChangesSummary = (changes: SuggestedChanges): string => {
    const parts: string[] = [];
    if (changes.subtask_updates.length > 0) {
      parts.push(`${changes.subtask_updates.length} updated`);
    }
    if (changes.new_subtasks.length > 0) {
      parts.push(`${changes.new_subtasks.length} new`);
    }
    if (changes.delete_subtask_ids.length > 0) {
      parts.push(`${changes.delete_subtask_ids.length} deleted`);
    }
    if (changes.new_waves) {
      parts.push(`${changes.new_waves.length} waves`);
    }
    return parts.join(", ") || "No changes";
  };

  return (
    <Modal
      title={
        <Space>
          <ThunderboltOutlined />
          <span>AI Suggestions</span>
        </Space>
      }
      open={visible}
      onCancel={onClose}
      width={800}
      footer={[
        <Button key="close" onClick={onClose}>
          Close
        </Button>,
        <Button
          key="apply-all"
          type="primary"
          onClick={onApplyAll}
          disabled={suggestionList.length === 0}
        >
          Apply All ({suggestionList.length})
        </Button>,
      ]}
    >
      {/* Parallelism Score Comparison */}
      <Row gutter={16} style={{ marginBottom: 24 }}>
        <Col span={8}>
          <Statistic
            title="Current Score"
            value={(current_score * 100).toFixed(1)}
            suffix="%"
            valueStyle={{ color: "#666" }}
          />
        </Col>
        <Col span={8}>
          <Statistic
            title="Optimized Score"
            value={(optimized_score * 100).toFixed(1)}
            suffix="%"
            valueStyle={{ color: hasImprovements ? "#52c41a" : "#666" }}
          />
        </Col>
        <Col span={8}>
          <Statistic
            title="Improvement"
            value={improvement.toFixed(1)}
            suffix="%"
            prefix={hasImprovements ? <CheckCircleOutlined /> : <CloseCircleOutlined />}
            valueStyle={{ color: hasImprovements ? "#52c41a" : "#999" }}
          />
        </Col>
      </Row>

      <Divider />

      {/* Suggestions List */}
      {suggestionList.length === 0 ? (
        <div style={{ textAlign: "center", padding: "40px 0", color: "#999" }}>
          <CheckCircleOutlined style={{ fontSize: 48, marginBottom: 16 }} />
          <div>No suggestions found. Your plan looks good!</div>
        </div>
      ) : (
        <List
          dataSource={suggestionList}
          renderItem={(suggestion, index) => {
            const config = SUGGESTION_TYPE_CONFIG[suggestion.type];
            const confidencePercent = (suggestion.confidence * 100).toFixed(0);

            return (
              <List.Item
                key={index}
                actions={[
                  <Button
                    key="apply"
                    type="link"
                    onClick={() => onApply(suggestion)}
                  >
                    Apply
                  </Button>,
                ]}
              >
                <List.Item.Meta
                  avatar={
                    <Tag icon={config.icon} color={config.color}>
                      {config.label}
                    </Tag>
                  }
                  title={
                    <Space>
                      <Text>{suggestion.description}</Text>
                      <Tag color={suggestion.confidence > 0.7 ? "green" : "orange"}>
                        {confidencePercent}% confidence
                      </Tag>
                    </Space>
                  }
                  description={
                    <Text type="secondary">
                      Changes: {getChangesSummary(suggestion.changes)}
                    </Text>
                  }
                />
              </List.Item>
            );
          }}
        />
      )}
    </Modal>
  );
}
