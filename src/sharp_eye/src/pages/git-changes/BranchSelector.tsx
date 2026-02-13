import { Select, Space, Tag, App } from "antd";
import { useCustom, useCustomMutation } from "@refinedev/core";
import { CheckCircleOutlined, RocketOutlined } from "@ant-design/icons";

interface GitBranch {
  name: string;
  current: boolean;
  commit_hash: string;
  commit_message: string;
  commit_date: string;
  author: string;
  is_apex_branch: boolean;
}

export const BranchSelector: React.FC = () => {
  const { message } = App.useApp();

  const { data, isLoading, refetch } = useCustom<GitBranch[]>({
    url: "/api/git/branches",
    method: "get",
    queryOptions: {
      refetchInterval: 10000,
    },
  });

  const { mutate: checkoutBranch } = useCustomMutation();

  // Ensure data is an array
  const rawBranches = data?.data;
  const branches = (Array.isArray(rawBranches) ? rawBranches : []) as GitBranch[];
  const currentBranch = branches.find((b) => b.current);

  // Sort: non-apex branches first, then apex branches
  const sortedBranches = [...branches].sort((a, b) => {
    if (a.is_apex_branch === b.is_apex_branch) {
      return a.name.localeCompare(b.name);
    }
    return a.is_apex_branch ? 1 : -1;
  });

  const handleBranchChange = (branchName: string) => {
    if (branchName === currentBranch?.name) {
      return;
    }

    checkoutBranch(
      {
        url: `/api/git/checkout?branch=${encodeURIComponent(branchName)}`,
        method: "post",
        values: {},
      },
      {
        onSuccess: () => {
          message.success(`Switched to branch "${branchName}"`);
          refetch();
        },
        onError: (error: any) => {
          const errorMsg = error?.response?.data?.detail || error?.detail || error?.message || "Failed to checkout branch";
          message.error(errorMsg, 10);
        },
      }
    );
  };

  return (
    <Space>
      <span style={{ color: "#8c8c8c" }}>Current Branch:</span>
      <Select
        value={currentBranch?.name}
        onChange={handleBranchChange}
        style={{ minWidth: 300 }}
        loading={isLoading}
        showSearch
        optionFilterProp="label"
      >
        {sortedBranches.map((branch) => (
          <Select.Option
            key={branch.name}
            value={branch.name}
            label={branch.name}
          >
            <Space>
              {branch.current && (
                <CheckCircleOutlined style={{ color: "#52c41a" }} />
              )}
              {branch.is_apex_branch && (
                <RocketOutlined style={{ color: "#1890ff" }} />
              )}
              <span>{branch.name}</span>
            </Space>
          </Select.Option>
        ))}
      </Select>
      <Space size={4}>
        <Tag color="blue">
          <RocketOutlined /> APEX: {branches.filter((b) => b.is_apex_branch).length}
        </Tag>
        <Tag>Total: {branches.length}</Tag>
      </Space>
    </Space>
  );
};
