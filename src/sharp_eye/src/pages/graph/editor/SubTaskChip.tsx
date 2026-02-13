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
          width: 120,
          height: 40,
          border: hasErrors ? "2px solid #ff4d4f" : "1px solid #d9d9d9",
          borderRadius: 4,
          padding: 0,
          backgroundColor: hasErrors ? "#fff1f0" : "#fff",
        }}
        styles={{
          body: {
            padding: "4px 8px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            height: "100%",
          },
        }}
      >
        <Space size={4} style={{ flex: 1, minWidth: 0 }}>
          <div {...listeners} {...attributes} style={{ cursor: "grab" }}>
            <DragOutlined style={{ fontSize: 12, color: "#8c8c8c" }} />
          </div>
          <Tooltip
            title={
              <div>
                <div>
                  <strong>ID:</strong> {subtask.id}
                </div>
                <div>
                  <strong>Description:</strong> {subtask.description}
                </div>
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
              }}
            >
              #{subtask.id} {truncatedDesc}
            </Text>
          </Tooltip>
          {hasErrors && (
            <ExclamationCircleOutlined
              style={{ fontSize: 12, color: "#ff4d4f" }}
            />
          )}
        </Space>
      </Card>
    </div>
  );
};
