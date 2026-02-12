import { useList, useCustomMutation, useInvalidate } from "@refinedev/core";
import { List } from "@refinedev/antd";
import { Table, Button, Upload, Space, Typography, Popconfirm, App, Modal } from "antd";
import {
  UploadOutlined,
  DeleteOutlined,
  FileTextOutlined,
  EyeOutlined,
} from "@ant-design/icons";
import { useState } from "react";
import type { UploadFile } from "antd";
import ReactMarkdown from "react-markdown";

const API_URL = "/api";

export const SkillList: React.FC = () => {
  const { message } = App.useApp();
  const invalidate = useInvalidate();
  const [viewModalOpen, setViewModalOpen] = useState(false);
  const [currentSkill, setCurrentSkill] = useState<{ name: string; content: string } | null>(null);
  const [loadingContent, setLoadingContent] = useState(false);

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

  const handleView = async (name: string) => {
    setLoadingContent(true);
    setViewModalOpen(true);
    try {
      const response = await fetch(`${API_URL}/skills/${name}`);
      if (response.ok) {
        const content = await response.text();
        setCurrentSkill({ name, content });
      } else {
        message.error("Failed to load skill content");
        setViewModalOpen(false);
      }
    } catch {
      message.error("Failed to load skill content");
      setViewModalOpen(false);
    } finally {
      setLoadingContent(false);
    }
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
          width={150}
          render={(_: unknown, record: { name: string }) => (
            <Space>
              <Button
                type="text"
                icon={<EyeOutlined />}
                size="small"
                onClick={() => handleView(record.name)}
              >
                View
              </Button>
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
            </Space>
          )}
        />
      </Table>

      <Modal
        title={
          <Space>
            <FileTextOutlined />
            {currentSkill?.name || "Skill Content"}
          </Space>
        }
        open={viewModalOpen}
        onCancel={() => {
          setViewModalOpen(false);
          setCurrentSkill(null);
        }}
        width={800}
        footer={[
          <Button
            key="close"
            onClick={() => {
              setViewModalOpen(false);
              setCurrentSkill(null);
            }}
          >
            Close
          </Button>,
        ]}
      >
        {loadingContent ? (
          <div style={{ padding: 24, textAlign: "center" }}>
            Loading...
          </div>
        ) : (
          <div
            className="markdown-content"
            style={{
              maxHeight: "60vh",
              overflow: "auto",
              padding: "16px 24px",
              background: "#0a0a0a",
              borderRadius: 4,
              border: "1px solid #333",
            }}
          >
            <ReactMarkdown
              components={{
                h1: ({ node, ...props }) => (
                  <h1 style={{ fontSize: 24, fontWeight: 600, marginTop: 24, marginBottom: 16, borderBottom: "1px solid #333", paddingBottom: 8 }} {...props} />
                ),
                h2: ({ node, ...props }) => (
                  <h2 style={{ fontSize: 20, fontWeight: 600, marginTop: 20, marginBottom: 12 }} {...props} />
                ),
                h3: ({ node, ...props }) => (
                  <h3 style={{ fontSize: 16, fontWeight: 600, marginTop: 16, marginBottom: 10 }} {...props} />
                ),
                p: ({ node, ...props }) => (
                  <p style={{ marginBottom: 12, lineHeight: 1.6 }} {...props} />
                ),
                code: ({ node, inline, className, ...props }) => (
                  inline ? (
                    <code
                      style={{
                        background: "#1a1a1a",
                        padding: "2px 6px",
                        borderRadius: 3,
                        fontSize: 12,
                        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
                      }}
                      {...props}
                    />
                  ) : (
                    <code
                      style={{
                        display: "block",
                        background: "#1a1a1a",
                        padding: 12,
                        borderRadius: 4,
                        fontSize: 12,
                        fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
                        overflowX: "auto",
                        lineHeight: 1.5,
                      }}
                      {...props}
                    />
                  )
                ),
                pre: ({ node, ...props }) => (
                  <pre style={{ margin: "12px 0" }} {...props} />
                ),
                ul: ({ node, ordered, ...props }) => (
                  <ul style={{ marginLeft: 24, marginBottom: 12 }} {...props} />
                ),
                ol: ({ node, ordered, start, ...props }) => (
                  <ol style={{ marginLeft: 24, marginBottom: 12 }} {...props} />
                ),
                li: ({ node, ordered, index, ...props }) => (
                  <li style={{ marginBottom: 4 }} {...props} />
                ),
                blockquote: ({ node, ...props }) => (
                  <blockquote
                    style={{
                      borderLeft: "3px solid #1677ff",
                      paddingLeft: 16,
                      marginLeft: 0,
                      color: "#888",
                      fontStyle: "italic",
                    }}
                    {...props}
                  />
                ),
              }}
            >
              {currentSkill?.content || "No content"}
            </ReactMarkdown>
          </div>
        )}
      </Modal>
    </List>
  );
};
