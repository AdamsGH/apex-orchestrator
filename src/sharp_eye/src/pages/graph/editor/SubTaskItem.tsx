import { Card, Space, Tag, Typography, Button } from "antd";
import { HolderOutlined, WarningOutlined, DeleteOutlined } from "@ant-design/icons";
import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";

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

interface SubTaskItemProps {
  subtask: SubTask;
  isSelected: boolean;
  onSelect: (id: number) => void;
  onDelete?: (id: number) => void;
  hasError?: boolean;
}

export const SubTaskItem: React.FC<SubTaskItemProps> = ({
  subtask,
  isSelected,
  onSelect,
  onDelete,
  hasError = false,
}) => {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: subtask.id });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  };

  // Truncate description to 60 characters
  const truncatedDesc =
    subtask.description.length > 60
      ? subtask.description.substring(0, 60) + "..."
      : subtask.description;

  return (
    <div ref={setNodeRef} style={style}>
      <Card
        size="small"
        hoverable
        onClick={() => onSelect(subtask.id)}
        style={{
          marginBottom: 8,
          cursor: "pointer",
          borderColor: isSelected
            ? "#1890ff"
            : hasError
              ? "#ff4d4f"
              : undefined,
          borderWidth: isSelected ? 2 : 1,
          backgroundColor: hasError ? "#2a1215" : undefined,
        }}
        styles={{ body: { padding: "8px 12px" } }}
      >
        <div style={{ display: "flex", alignItems: "start", width: "100%" }}>
          {/* Drag Handle */}
          <div
            {...attributes}
            {...listeners}
            style={{
              cursor: "grab",
              display: "flex",
              alignItems: "center",
              padding: "4px",
              marginRight: 8,
            }}
          >
            <HolderOutlined style={{ fontSize: 16, color: "#8c8c8c" }} />
          </div>

          {/* Content */}
          <div style={{ flex: 1, minWidth: 0 }}>
            <Space size="small" style={{ width: "100%", flexWrap: "wrap" }}>
              {/* ID Badge */}
              <Tag color="blue" style={{ margin: 0 }}>
                #{subtask.id}
              </Tag>

              {/* Error Indicator */}
              {hasError && (
                <WarningOutlined style={{ color: "#ff4d4f", fontSize: 14 }} />
              )}

              {/* Description */}
              <Text
                style={{
                  flex: 1,
                  fontSize: 13,
                  color: hasError ? "#ff4d4f" : undefined,
                }}
                ellipsis={{ tooltip: subtask.description }}
              >
                {truncatedDesc}
              </Text>
            </Space>

            {/* Metadata */}
            <Space size={4} style={{ marginTop: 4 }}>
              {subtask.files.length > 0 && (
                <Tag color="green" style={{ fontSize: 11, margin: 0 }}>
                  {subtask.files.length} file{subtask.files.length !== 1 ? "s" : ""}
                </Tag>
              )}
              {subtask.depends_on.length > 0 && (
                <Tag color="orange" style={{ fontSize: 11, margin: 0 }}>
                  {subtask.depends_on.length} dep{subtask.depends_on.length !== 1 ? "s" : ""}
                </Tag>
              )}
            </Space>
          </div>

          {/* Delete Button */}
          {onDelete && (
            <Button
              danger
              size="small"
              icon={<DeleteOutlined />}
              onClick={(e) => {
                e.stopPropagation();
                onDelete(subtask.id);
              }}
              style={{ marginLeft: "auto" }}
            />
          )}
        </div>
      </Card>
    </div>
  );
};

export default SubTaskItem;
