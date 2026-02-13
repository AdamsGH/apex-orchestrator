import { Form, Input, Select, Button, Space, Card } from "antd";
import { SaveOutlined, CloseOutlined, DeleteOutlined } from "@ant-design/icons";
import { useState, useEffect } from "react";
import { useReviewStateContext } from "../hooks/useReviewState";

const { TextArea } = Input;

interface SubTask {
  id: number;
  description: string;
  files: string[];
  read_files: string[];
  depends_on: number[];
  model: string;
  status: string;
}

interface SubTaskEditorProps {
  subtask: SubTask;
  allSubtasks: SubTask[];
  onClose?: () => void;
  onDelete?: () => void;
  runId: string;
}

export const SubTaskEditor: React.FC<SubTaskEditorProps> = ({
  subtask,
  allSubtasks,
  onClose,
  onDelete,
  runId,
}) => {
  const [form] = Form.useForm();
  const { updateSubtask, isUpdating } = useReviewStateContext();
  const [hasChanges, setHasChanges] = useState(false);

  // Initialize form with subtask data
  useEffect(() => {
    form.resetFields();
    form.setFieldsValue({
      description: subtask.description,
      files: subtask.files,
      read_files: subtask.read_files,
      depends_on: subtask.depends_on,
      model: subtask.model,
    });
  }, [subtask, form]);

  const handleSave = async () => {
    try {
      const values = await form.validateFields();

      // Only send changed fields
      const updates: any = { id: subtask.id };

      if (values.description !== subtask.description) {
        updates.description = values.description;
        console.log("SubTaskEditor: description changed", {
          from: subtask.description,
          to: values.description,
        });
      }
      if (JSON.stringify(values.files) !== JSON.stringify(subtask.files)) {
        updates.files = values.files;
      }
      if (
        JSON.stringify(values.read_files) !== JSON.stringify(subtask.read_files)
      ) {
        updates.read_files = values.read_files;
      }
      if (
        JSON.stringify(values.depends_on) !== JSON.stringify(subtask.depends_on)
      ) {
        updates.depends_on = values.depends_on;
      }
      if (values.model !== subtask.model) {
        updates.model = values.model;
      }

      // Only update if there are changes
      if (Object.keys(updates).length > 1) {
        console.log("SubTaskEditor: calling updateSubtask with", updates);
        updateSubtask(updates);
        setHasChanges(false);
        onClose?.();
      }
    } catch (error) {
      console.error("Validation failed:", error);
    }
  };

  const handleCancel = () => {
    form.resetFields();
    setHasChanges(false);
    onClose?.();
  };

  // Available dependencies (other subtasks except self)
  const availableDeps = allSubtasks
    .filter((st) => st.id !== subtask.id)
    .map((st) => ({
      label: `#${st.id}: ${st.description.slice(0, 50)}${st.description.length > 50 ? "..." : ""}`,
      value: st.id,
    }));

  return (
    <Card
      style={{ marginBottom: 16, border: "1px solid #1677ff" }}
      title={`Edit Subtask #${subtask.id}`}
      extra={
        <Space>
          <Button
            icon={<SaveOutlined />}
            type="primary"
            size="small"
            onClick={handleSave}
            loading={isUpdating}
            disabled={!hasChanges}
          >
            Save
          </Button>
          <Button icon={<CloseOutlined />} size="small" onClick={handleCancel}>
            Cancel
          </Button>
          {onDelete && (
            <Button
              icon={<DeleteOutlined />}
              danger
              size="small"
              onClick={onDelete}
            >
              Delete
            </Button>
          )}
        </Space>
      }
    >
      <Form
        form={form}
        layout="vertical"
        onValuesChange={() => setHasChanges(true)}
      >
        <Form.Item
          name="description"
          label="Description"
          rules={[
            { required: true, message: "Description is required" },
            { max: 5000, message: "Description too long (max 5000 chars)" },
          ]}
        >
          <TextArea
            rows={3}
            placeholder="Describe what this subtask should do..."
            autoSize={{ minRows: 3, maxRows: 8 }}
          />
        </Form.Item>

        <Form.Item
          name="files"
          label="Files to Modify"
          tooltip="Files that this subtask will write to"
        >
          <Select
            mode="tags"
            placeholder="e.g., src/models.py, frontend/App.tsx"
            style={{ width: "100%" }}
            options={[]}
            tokenSeparators={[","]}
          />
        </Form.Item>

        <Form.Item
          name="read_files"
          label="Files to Read"
          tooltip="Files this subtask needs for context (read-only)"
        >
          <Select
            mode="tags"
            placeholder="e.g., src/config.py"
            style={{ width: "100%" }}
            options={[]}
            tokenSeparators={[","]}
          />
        </Form.Item>

        <Form.Item
          name="depends_on"
          label="Dependencies"
          tooltip="Other subtasks that must complete before this one"
        >
          <Select
            mode="multiple"
            placeholder="Select subtasks this depends on..."
            options={availableDeps}
            showSearch
            filterOption={(input, option) =>
              (option?.label ?? "").toLowerCase().includes(input.toLowerCase())
            }
          />
        </Form.Item>

        <Form.Item
          name="model"
          label="LLM Model"
          tooltip="Which model to use for this subtask"
          rules={[{ required: true }]}
        >
          <Select
            options={[
              { label: "Haiku (Fast, Cheap)", value: "haiku" },
              { label: "Sonnet (Balanced)", value: "sonnet" },
              { label: "Cheap (Cheapest)", value: "cheap" },
              { label: "Large (Large Context)", value: "large" },
            ]}
          />
        </Form.Item>
      </Form>
    </Card>
  );
};
