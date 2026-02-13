import { Alert, Badge, Card, Collapse, Space, Tag, Typography } from "antd";
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  WarningOutlined,
} from "@ant-design/icons";
import { ValidationResult } from "../hooks/useClientValidation";

const { Panel } = Collapse;
const { Text } = Typography;

interface ValidationPreviewProps {
  validationResult: ValidationResult;
}

export const ValidationPreview: React.FC<ValidationPreviewProps> = ({
  validationResult,
}) => {
  const { isValid, errors, warnings } = validationResult;

  const getErrorTypeLabel = (
    type: string
  ): { label: string; color: string } => {
    switch (type) {
      case "cycle":
        return { label: "Circular Dependency", color: "red" };
      case "missing_dep":
        return { label: "Missing Dependency", color: "red" };
      case "self_ref":
        return { label: "Self Reference", color: "red" };
      case "wave_order":
        return { label: "Wave Ordering", color: "orange" };
      case "file_conflict":
        return { label: "File Conflict", color: "volcano" };
      case "path_security":
        return { label: "Path Security", color: "red" };
      default:
        return { label: type, color: "default" };
    }
  };

  return (
    <Space direction="vertical" style={{ width: "100%" }} size="middle">
      {/* Status Summary */}
      <Card size="small">
        <Space>
          {isValid ? (
            <>
              <CheckCircleOutlined
                style={{ fontSize: 20, color: "#52c41a" }}
              />
              <Text strong style={{ color: "#52c41a" }}>
                Validation Passed
              </Text>
            </>
          ) : (
            <>
              <CloseCircleOutlined style={{ fontSize: 20, color: "#ff4d4f" }} />
              <Text strong style={{ color: "#ff4d4f" }}>
                Validation Failed
              </Text>
            </>
          )}

          <Badge
            count={errors.length}
            style={{ backgroundColor: "#ff4d4f", marginLeft: 8 }}
          />
          {warnings.length > 0 && (
            <Badge
              count={warnings.length}
              style={{ backgroundColor: "#faad14" }}
            />
          )}
        </Space>
      </Card>

      {/* Errors */}
      {errors.length > 0 && (
        <Alert
          type="error"
          message={`${errors.length} Error${errors.length !== 1 ? "s" : ""} Found`}
          description={
            <Collapse
              ghost
              defaultActiveKey={errors.length <= 3 ? ["0", "1", "2"] : []}
            >
              {errors.map((error, idx) => {
                const { label, color } = getErrorTypeLabel(error.type);
                return (
                  <Panel
                    key={idx}
                    header={
                      <Space>
                        <Tag color={color}>{label}</Tag>
                        {error.waveIdx !== undefined && (
                          <Tag color="blue">Wave {error.waveIdx}</Tag>
                        )}
                      </Space>
                    }
                  >
                    <Space direction="vertical" size="small">
                      <Text>{error.message}</Text>
                      {error.subtaskIds.length > 0 && (
                        <div>
                          <Text type="secondary">Affected subtasks: </Text>
                          {error.subtaskIds.map((id) => (
                            <Tag key={id} color="red" style={{ margin: 2 }}>
                              #{id}
                            </Tag>
                          ))}
                        </div>
                      )}
                    </Space>
                  </Panel>
                );
              })}
            </Collapse>
          }
          showIcon
          icon={<CloseCircleOutlined />}
        />
      )}

      {/* Warnings */}
      {warnings.length > 0 && (
        <Alert
          type="warning"
          message={`${warnings.length} Warning${warnings.length !== 1 ? "s" : ""}`}
          description={
            <Collapse ghost>
              {warnings.map((warning, idx) => {
                const { label, color } = getErrorTypeLabel(warning.type);
                return (
                  <Panel
                    key={idx}
                    header={
                      <Space>
                        <Tag color={color}>{label}</Tag>
                      </Space>
                    }
                  >
                    <Space direction="vertical" size="small">
                      <Text>{warning.message}</Text>
                      {warning.subtaskIds.length > 0 && (
                        <div>
                          <Text type="secondary">Affected subtasks: </Text>
                          {warning.subtaskIds.map((id) => (
                            <Tag key={id} color="orange" style={{ margin: 2 }}>
                              #{id}
                            </Tag>
                          ))}
                        </div>
                      )}
                    </Space>
                  </Panel>
                );
              })}
            </Collapse>
          }
          showIcon
          icon={<WarningOutlined />}
        />
      )}

      {/* Success Message */}
      {isValid && warnings.length === 0 && (
        <Alert
          type="success"
          message="All validation checks passed!"
          description="The subtask graph is valid and ready for execution."
          showIcon
        />
      )}

      {/* Info about backend validation */}
      <Alert
        type="info"
        message="Note: Backend will re-validate before execution"
        description="This is a client-side preview. The backend will perform final validation when you save changes."
        showIcon
        closable
      />
    </Space>
  );
};
