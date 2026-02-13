import { useEffect } from "react";
import { useCustom } from "@refinedev/core";
import { Card, Tabs, Typography, Tag, Space, Alert } from "antd";
import {
  BranchesOutlined,
  FileTextOutlined,
  HistoryOutlined,
} from "@ant-design/icons";
import { GitStatusPanel } from "./GitStatusPanel";
import { GitBranchesPanel } from "./GitBranchesPanel";
import { GitCommitsPanel } from "./GitCommitsPanel";
import { BranchSelector } from "./BranchSelector";
import { GitStashManager } from "./GitStashManager";

const { Title } = Typography;

interface GitStatus {
  current_branch: string;
  changed_files: any[];
  staged_files: string[];
  unstaged_files: string[];
  untracked_files: string[];
  ahead: number;
  behind: number;
}

export const GitChangesPage: React.FC = () => {
  const { data: statusData, isLoading, refetch } = useCustom<GitStatus>({
    url: "/api/git/status",
    method: "get",
    queryOptions: {
      refetchInterval: 5000, // Auto-refresh every 5 seconds
    },
  });

  const status = statusData?.data;

  // Listen for git status changes from stash operations
  useEffect(() => {
    const handleStatusChange = () => {
      refetch();
    };
    window.addEventListener("git-status-changed", handleStatusChange);
    return () => {
      window.removeEventListener("git-status-changed", handleStatusChange);
    };
  }, [refetch]);

  return (
    <div>
      <Space direction="vertical" size="middle" style={{ width: "100%" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <Title level={4} style={{ margin: 0 }}>Git Changes</Title>
          <Space>
            <BranchSelector />
            <GitStashManager />
          </Space>
        </div>

        {status && (status.ahead > 0 || status.behind > 0) && (
          <Alert
            message={
              <Space>
                {status.ahead > 0 && (
                  <Tag color="green">↑ {status.ahead} ahead</Tag>
                )}
                {status.behind > 0 && (
                  <Tag color="orange">↓ {status.behind} behind</Tag>
                )}
              </Space>
            }
            type="info"
          />
        )}
      </Space>

      <Tabs
        style={{ marginTop: 16 }}
        defaultActiveKey="changes"
        items={[
          {
            key: "changes",
            label: (
              <span>
                <FileTextOutlined /> Changed Files
              </span>
            ),
            children: <GitStatusPanel status={status} isLoading={isLoading} />,
          },
          {
            key: "branches",
            label: (
              <span>
                <BranchesOutlined /> Branches
              </span>
            ),
            children: <GitBranchesPanel />,
          },
          {
            key: "commits",
            label: (
              <span>
                <HistoryOutlined /> Commit History
              </span>
            ),
            children: <GitCommitsPanel currentBranch={status?.current_branch} />,
          },
        ]}
      />
    </div>
  );
};
