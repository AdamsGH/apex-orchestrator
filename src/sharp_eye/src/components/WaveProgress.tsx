import { Steps } from "antd";
import {
  CheckCircleOutlined,
  SyncOutlined,
  ClockCircleOutlined,
  CloseCircleOutlined,
} from "@ant-design/icons";

interface WaveProgressProps {
  waves?: number[][];
  results?: Record<number, { success: boolean }>;
  currentWave?: number;
}

export const WaveProgress: React.FC<WaveProgressProps> = ({
  waves,
  results,
  currentWave,
}) => {
  if (!waves || waves.length === 0) return null;

  const items = waves.map((subtaskIds, idx) => {
    let status: "wait" | "process" | "finish" | "error" = "wait";
    let icon: React.ReactNode = <ClockCircleOutlined />;

    if (currentWave != null && idx < currentWave) {
      const allOk = subtaskIds.every((id) => results?.[id]?.success);
      status = allOk ? "finish" : "error";
      icon = allOk ? <CheckCircleOutlined /> : <CloseCircleOutlined />;
    } else if (currentWave != null && idx === currentWave) {
      status = "process";
      icon = <SyncOutlined spin />;
    }

    return {
      title: `Wave ${idx + 1}`,
      description: `${subtaskIds.length} subtask(s)`,
      status,
      icon,
    };
  });

  return <Steps items={items} size="small" />;
};
