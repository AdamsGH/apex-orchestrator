import { useDraggable } from "@dnd-kit/core";
import { CSS } from "@dnd-kit/utilities";
import { Card, Typography, Space, Tooltip } from "antd";
import { DragOutlined, ExclamationCircleOutlined } from "@ant-design/icons";
import type { ValidationError } from "../hooks/useClientValidation";

const { Text } = Typography;

interface SubTask {
  id: number;
  description: string;
  files: string[];
  read_files: string[];
  depends_on: number[];
  model: string;
  status: string;
}

interface SubTaskChipProps {
  subtask: SubTask;
  waveIdx: number;
  isDragging?: boolean;
  validationErrors?: ValidationError[];
}

export const SubTaskChip: React.FC<SubTaskChipProps> = ({
  subtask,
  waveIdx,
  validationErrors = [],
}) => {
  const { attributes, listeners, setNodeRef, transform, isDragging } =
    useDraggable({
      id: `subtask-${subtask.id}`,
      data: {
        subtaskId: subtask.id,
        sourceWaveIdx: waveIdx,
      },
    });

  const style = {
    transform: CSS.Translate.toString(transform),
    opacity: isDragging ? 0.5 : 1,
    cursor: isDragging ? "grabbing" : "grab",
  };

  // Check if this subtask has validation errors
  const hasErrors = validationErrors.some((err) =>
    err.subtaskIds.includes(subtask.id)
  );

  // Truncate description to 30 chars
  const truncatedDesc =
    subtask.description.length > 30
      ? subtask.description.substring(0, 30) + "..."
      : subtask.description;

  const errorMessages = validationErrors
    .filter((err) => err.subtaskIds.includes(subtask.id))
    .map((err) => err.message);

  return (
    <div ref={setNodeRef} style={style}>
      <Card
        size="small"
        style={{
          width: 180,
          minHeight: 60,
          border: hasErrors ? "2px solid #ff4d4f" : "1px solid #434343",
          borderRadius: 6,
          padding: 0,
          backgroundColor: hasErrors ? "#2a1215" : "#1a1a1a",
          transition: "all 0.2s ease",
        }}
        styles={{
          body: {
            padding: "8px 10px",
            height: "100%",
          },
        }}
      >
        <Space direction="vertical" size={4} style={{ width: "100%" }}>
          {/* Header: Drag + ID + Error */}
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <Space size={4}>
              <div {...listeners} {...attributes} style={{ cursor: "grab" }}>
                <DragOutlined style={{ fontSize: 12, color: "#8c8c8c" }} />
              </div>
              <Text strong style={{ fontSize: 12, color: "#1890ff" }}>
                #{subtask.id}
              </Text>
            </Space>
            {hasErrors && (
              <ExclamationCircleOutlined
                style={{ fontSize: 12, color: "#ff4d4f" }}
              />
            )}
          </div>

          {/* Description */}
          <Tooltip
            title={
              <div>
                <div>
                  <strong>Description:</strong> {subtask.description}
                </div>
                {subtask.files.length > 0 && (
                  <div style={{ marginTop: 4 }}>
                    <strong>Files:</strong> {subtask.files.join(", ")}
                  </div>
                )}
                {subtask.depends_on.length > 0 && (
                  <div style={{ marginTop: 4 }}>
                    <strong>Dependencies:</strong> {subtask.depends_on.join(", ")}
                  </div>
                )}
                {hasErrors && (
                  <div style={{ marginTop: 8, color: "#ff4d4f" }}>
                    <strong>Errors:</strong>
                    <ul style={{ margin: "4px 0 0 0", paddingLeft: 16 }}>
                      {errorMessages.map((msg, idx) => (
                        <li key={idx}>{msg}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            }
          >
            <Text
              style={{
                fontSize: 11,
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
                display: "block",
                color: hasErrors ? "#ff4d4f" : "#d9d9d9",
              }}
            >
              {truncatedDesc}
            </Text>
          </Tooltip>

          {/* Metadata Tags */}
          {(subtask.files.length > 0 || subtask.depends_on.length > 0) && (
            <Space size={4}>
              {subtask.files.length > 0 && (
                <Text type="secondary" style={{ fontSize: 10 }}>
                  📄 {subtask.files.length}
                </Text>
              )}
              {subtask.depends_on.length > 0 && (
                <Text type="secondary" style={{ fontSize: 10 }}>
                  🔗 {subtask.depends_on.length}
                </Text>
              )}
            </Space>
          )}
        </Space>
      </Card>
    </div>
  );
};
