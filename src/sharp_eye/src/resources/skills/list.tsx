import { useList, useCustomMutation, useInvalidate } from "@refinedev/core";
import { List } from "@refinedev/antd";
import { Table, Button, Upload, Space, Typography, Popconfirm, App } from "antd";
import {
  UploadOutlined,
  DeleteOutlined,
  FileTextOutlined,
} from "@ant-design/icons";
import type { UploadFile } from "antd";

const API_URL = "/api";

export const SkillList: React.FC = () => {
  const { message } = App.useApp();
  const invalidate = useInvalidate();

  const { data, isLoading } = useList({
    resource: "skills",
  });

  const { mutate: deleteSkill } = useCustomMutation();

  const skills = data?.data ?? [];

  const handleUpload = async (file: UploadFile) => {
    const formData = new FormData();
    formData.append("file", file as unknown as Blob);

    try {
      const response = await fetch(`${API_URL}/skills`, {
        method: "POST",
        body: formData,
      });
      if (response.ok) {
        message.success("Skill uploaded");
        invalidate({ resource: "skills", invalidates: ["list"] });
      } else {
        const err = await response.json();
        message.error(err.detail || "Upload failed");
      }
    } catch {
      message.error("Upload failed");
    }

    return false; // prevent default upload
  };

  const handleDelete = (name: string) => {
    deleteSkill(
      {
        url: `${API_URL}/skills/${name}`,
        method: "delete",
        values: {},
      },
      {
        onSuccess: () => {
          message.success("Skill deleted");
          invalidate({ resource: "skills", invalidates: ["list"] });
        },
      }
    );
  };

  return (
    <List
      headerButtons={
        <Upload
          beforeUpload={handleUpload}
          showUploadList={false}
          accept=".md"
        >
          <Button type="primary" icon={<UploadOutlined />}>
            Upload Skill
          </Button>
        </Upload>
      }
    >
      <Table
        dataSource={skills}
        rowKey="name"
        loading={isLoading}
        size="small"
      >
        <Table.Column
          title="Name"
          dataIndex="name"
          render={(name: string) => (
            <Space>
              <FileTextOutlined />
              <Typography.Text>{name}</Typography.Text>
            </Space>
          )}
        />
        <Table.Column
          title="Size"
          dataIndex="size"
          width={120}
          render={(size: number) =>
            size < 1024
              ? `${size} B`
              : `${(size / 1024).toFixed(1)} KB`
          }
        />
        <Table.Column
          title="Actions"
          width={100}
          render={(_: unknown, record: { name: string }) => (
            <Popconfirm
              title="Delete this skill?"
              onConfirm={() => handleDelete(record.name)}
            >
              <Button
                type="text"
                danger
                icon={<DeleteOutlined />}
                size="small"
              />
            </Popconfirm>
          )}
        />
      </Table>
    </List>
  );
};
