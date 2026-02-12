import { useCustomMutation, useNavigation } from "@refinedev/core";
import { Create } from "@refinedev/antd";
import { Form, Input, Button } from "antd";
import { SendOutlined } from "@ant-design/icons";

interface TaskFormValues {
  description: string;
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
        values: { description: values.description },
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
