import { useCustomMutation, useNavigation } from "@refinedev/core";
import { Create } from "@refinedev/antd";
import { Form, Input, Button, Checkbox, Space, Typography, Tooltip } from "antd";
import { SendOutlined, QuestionCircleOutlined } from "@ant-design/icons";

const { Text } = Typography;

interface TaskFormValues {
  description: string;
  no_confirm?: boolean;
}

export const TaskCreate: React.FC = () => {
  const [form] = Form.useForm<TaskFormValues>();
  const { show } = useNavigation();
  const { mutate, isLoading } = useCustomMutation();

  const onFinish = (values: TaskFormValues) => {
    mutate(
      {
        url: "/api/tasks",
        method: "post",
        values: {
          description: values.description,
          require_review: values.no_confirm ? false : undefined,
        },
      },
      {
        onSuccess: (response) => {
          const runId = (response?.data as { run_id?: string })?.run_id;
          if (runId) {
            show("tasks", runId);
          }
        },
      }
    );
  };

  return (
    <Create
      saveButtonProps={{ style: { display: "none" } }}
      title="Create Task"
    >
      <Form form={form} layout="vertical" onFinish={onFinish}>
        <Form.Item
          label="Task Description"
          name="description"
          rules={[{ required: true, message: "Please enter a task description" }]}
        >
          <Input.TextArea
            rows={4}
            placeholder="Describe what you want the orchestrator to do..."
          />
        </Form.Item>
        <Form.Item name="no_confirm" valuePropName="checked">
          <Checkbox>
            <Space>
              <Text>Skip manual review (auto-approve decomposition plan)</Text>
              <Tooltip title="If enabled, the task will automatically approve the decomposition plan without waiting for manual review">
                <QuestionCircleOutlined style={{ color: "#999" }} />
              </Tooltip>
            </Space>
          </Checkbox>
        </Form.Item>
        <Form.Item>
          <Button
            type="primary"
            htmlType="submit"
            icon={<SendOutlined />}
            loading={isLoading}
            size="large"
          >
            Run Task
          </Button>
        </Form.Item>
      </Form>
    </Create>
  );
};
