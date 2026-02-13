import { useDroppable } from "@dnd-kit/core";
import { Card, Typography, Space, Empty } from "antd";
import { SubTaskChip } from "./SubTaskChip";
import type { ValidationResult } from "../hooks/useClientValidation";

const { Title, Text } = Typography;

interface SubTask {
  id: number;
  description: string;
  files: string[];
  read_files: string[];
  depends_on: number[];
  model: string;
  status: string;
}

interface WaveLaneProps {
  waveIdx: number;
  subtasks: SubTask[];
  validationResult: ValidationResult;
  isOver?: boolean;
  wouldViolate?: boolean;
}

export const WaveLane: React.FC<WaveLaneProps> = ({
  waveIdx,
  subtasks,
  validationResult,
  isOver = false,
  wouldViolate = false,
}) => {
  const { setNodeRef } = useDroppable({
    id: `wave-${waveIdx}`,
    data: {
      waveIdx,
    },
  });

  // Determine border color based on drop state
  let borderColor = "#d9d9d9";
  let backgroundColor = "#fafafa";

  if (isOver) {
    if (wouldViolate) {
      borderColor = "#ff4d4f";
      backgroundColor = "#fff1f0";
    } else {
      borderColor = "#52c41a";
      backgroundColor = "#f6ffed";
    }
  }

  // Check if this wave has validation errors
  const waveErrors = validationResult.errors.filter(
    (err) => err.waveIdx === waveIdx
  );
  const hasErrors = waveErrors.length > 0;

  if (hasErrors && !isOver) {
    borderColor = "#ff4d4f";
  }

  return (
    <div ref={setNodeRef} style={{ minWidth: 200 }}>
      <Card
        size="small"
        style={{
          minHeight: 80,
          border: `2px solid ${borderColor}`,
          backgroundColor,
          transition: "all 0.2s ease",
        }}
        styles={{
          body: {
            padding: 12,
          },
        }}
      >
        <Space direction="vertical" size="small" style={{ width: "100%" }}>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
            }}
          >
            <Title level={5} style={{ margin: 0 }}>
              Wave {waveIdx + 1}
            </Title>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {subtasks.length} subtask{subtasks.length !== 1 ? "s" : ""}
            </Text>
          </div>

          {subtasks.length === 0 ? (
            <Empty
              image={Empty.PRESENTED_IMAGE_SIMPLE}
              description={
                <Text type="secondary" style={{ fontSize: 12 }}>
                  Drop here
                </Text>
              }
              style={{ margin: "8px 0" }}
            />
          ) : (
            <Space
              direction="vertical"
              size={8}
              style={{ width: "100%", alignItems: "flex-start" }}
            >
              {subtasks.map((subtask) => (
                <SubTaskChip
                  key={subtask.id}
                  subtask={subtask}
                  waveIdx={waveIdx}
                  validationErrors={validationResult.errors.filter((err) =>
                    err.subtaskIds.includes(subtask.id)
                  )}
                />
              ))}
            </Space>
          )}

          {hasErrors && (
            <div
              style={{
                marginTop: 8,
                padding: 8,
                backgroundColor: "#fff1f0",
                borderRadius: 4,
                border: "1px solid #ffccc7",
              }}
            >
              <Text type="danger" style={{ fontSize: 11 }}>
                {waveErrors.length} error{waveErrors.length !== 1 ? "s" : ""} in
                this wave
              </Text>
            </div>
          )}
        </Space>
      </Card>
    </div>
  );
};
