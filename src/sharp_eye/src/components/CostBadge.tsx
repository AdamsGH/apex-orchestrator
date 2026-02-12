import { Tag } from "antd";
import { DollarOutlined } from "@ant-design/icons";

interface CostBadgeProps {
  cost?: number;
}

export const CostBadge: React.FC<CostBadgeProps> = ({ cost }) => {
  if (cost == null) return null;
  return (
    <Tag color="gold" icon={<DollarOutlined />}>
      ${cost.toFixed(4)}
    </Tag>
  );
};
