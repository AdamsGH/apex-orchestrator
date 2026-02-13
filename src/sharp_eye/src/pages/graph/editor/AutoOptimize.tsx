import { useState } from "react";
import { Button, Tooltip, Modal, Space, Typography, Alert } from "antd";
import { ThunderboltOutlined } from "@ant-design/icons";

const { Text } = Typography;

interface SubTask {
  id: number;
  description: string;
  files: string[];
  read_files: string[];
  depends_on: number[];
  model: string;
  status: string;
}

interface AutoOptimizeProps {
  subtasks: SubTask[];
  waves: number[][];
  onOptimize: (newWaves: number[][]) => void;
}

/**
 * Check if two subtasks have file conflicts
 */
function hasFileConflict(st1: SubTask, st2: SubTask): boolean {
  const files1 = new Set([...st1.files, ...st1.read_files]);
  const files2 = new Set([...st2.files, ...st2.read_files]);

  for (const f of files1) {
    if (files2.has(f)) return true;
  }
  return false;
}

/**
 * Topological sort to maximize parallelism
 * Assigns each subtask to the earliest possible wave while respecting:
 * 1. Dependency ordering (dependencies must be in earlier waves)
 * 2. File conflicts (no two subtasks in same wave can modify same files)
 */
function topologicalWaveSort(subtasks: SubTask[]): number[][] {
  // Build dependency map
  const deps = new Map<number, Set<number>>();
  for (const st of subtasks) {
    deps.set(st.id, new Set(st.depends_on || []));
  }

  // Track which subtasks have been assigned to waves
  const waveAssignment = new Map<number, number>();
  const processed = new Set<number>();

  // Iteratively assign subtasks to waves
  while (processed.size < subtasks.length) {
    let madeProgress = false;

    for (const st of subtasks) {
      if (processed.has(st.id)) continue;

      // Check if all dependencies are processed
      const allDepsProcessed = [...(deps.get(st.id) || [])].every((depId) =>
        processed.has(depId)
      );

      if (allDepsProcessed) {
        // Find earliest wave where:
        // 1. All dependencies are in earlier waves
        // 2. No file conflicts with other subtasks in the wave
        let wave = 0;

        // Start from the wave after the latest dependency
        const depWaves = [...(deps.get(st.id) || [])]
          .map((depId) => waveAssignment.get(depId))
          .filter((w): w is number => w !== undefined);

        if (depWaves.length > 0) {
          wave = Math.max(...depWaves) + 1;
        }

        // Find first wave without file conflicts
        while (true) {
          const waveSubtasks = [...waveAssignment.entries()]
            .filter(([_, w]) => w === wave)
            .map(([id, _]) => subtasks.find((s) => s.id === id)!)
            .filter((s) => s !== undefined);

          const hasConflict = waveSubtasks.some((ws) =>
            hasFileConflict(ws, st)
          );

          if (!hasConflict) {
            waveAssignment.set(st.id, wave);
            processed.add(st.id);
            madeProgress = true;
            break;
          }
          wave++;
        }
      }
    }

    // Safety check: if no progress was made, we have a cycle or invalid graph
    if (!madeProgress && processed.size < subtasks.length) {
      console.error("Cannot optimize: circular dependencies or invalid graph");
      break;
    }
  }

  // Convert to waves array
  const maxWave = Math.max(...waveAssignment.values(), -1);
  const waves: number[][] = Array.from({ length: maxWave + 1 }, () => []);

  for (const [id, wave] of waveAssignment) {
    waves[wave].push(id);
  }

  return waves;
}

export const AutoOptimize: React.FC<AutoOptimizeProps> = ({
  subtasks,
  waves,
  onOptimize,
}) => {
  const [showPreview, setShowPreview] = useState(false);
  const [optimizedWaves, setOptimizedWaves] = useState<number[][]>([]);

  const handleOptimize = () => {
    const newWaves = topologicalWaveSort(subtasks);
    setOptimizedWaves(newWaves);
    setShowPreview(true);
  };

  const handleApply = () => {
    onOptimize(optimizedWaves);
    setShowPreview(false);
  };

  // Check if already optimal (same number of waves)
  const isAlreadyOptimal = waves.length === topologicalWaveSort(subtasks).length;

  return (
    <>
      <Tooltip
        title={
          isAlreadyOptimal
            ? "Waves are already optimized for maximum parallelism"
            : "Maximize parallelism by moving subtasks to earliest possible waves"
        }
      >
        <Button
          icon={<ThunderboltOutlined />}
          onClick={handleOptimize}
          disabled={isAlreadyOptimal}
        >
          Auto-Optimize Waves
        </Button>
      </Tooltip>

      <Modal
        title="Auto-Optimize Preview"
        open={showPreview}
        onCancel={() => setShowPreview(false)}
        onOk={handleApply}
        okText="Apply Optimization"
        cancelText="Cancel"
        width={600}
      >
        <Space direction="vertical" style={{ width: "100%" }} size="middle">
          <Alert
            type="info"
            message="Optimization Strategy"
            description="Subtasks are assigned to the earliest possible wave while respecting dependencies and avoiding file conflicts. This maximizes parallelism."
            showIcon
          />

          <div>
            <Text strong>Current Configuration:</Text>
            <div style={{ marginTop: 8 }}>
              <Text>Waves: {waves.length}</Text>
              <br />
              <Text>
                Avg subtasks/wave:{" "}
                {waves.length > 0
                  ? (subtasks.length / waves.length).toFixed(1)
                  : 0}
              </Text>
            </div>
          </div>

          <div>
            <Text strong>Optimized Configuration:</Text>
            <div style={{ marginTop: 8 }}>
              <Text>Waves: {optimizedWaves.length}</Text>
              <br />
              <Text>
                Avg subtasks/wave:{" "}
                {optimizedWaves.length > 0
                  ? (subtasks.length / optimizedWaves.length).toFixed(1)
                  : 0}
              </Text>
            </div>
          </div>

          {optimizedWaves.length < waves.length && (
            <Alert
              type="success"
              message={`Optimization will reduce waves from ${waves.length} to ${optimizedWaves.length}, improving parallelism!`}
              showIcon
            />
          )}

          {optimizedWaves.length === waves.length && (
            <Alert
              type="info"
              message="No improvement possible. Current wave structure is already optimal."
              showIcon
            />
          )}

          {optimizedWaves.length > waves.length && (
            <Alert
              type="warning"
              message={`Optimization will increase waves from ${waves.length} to ${optimizedWaves.length}. This may indicate file conflicts preventing parallelism.`}
              showIcon
            />
          )}

          <div>
            <Text strong>Wave Breakdown:</Text>
            <div
              style={{
                marginTop: 8,
                maxHeight: 200,
                overflowY: "auto",
                padding: 8,
                backgroundColor: "#1f1f1f",
                borderRadius: 4,
              }}
            >
              {optimizedWaves.map((wave, idx) => (
                <div key={idx} style={{ marginBottom: 4 }}>
                  <Text type="secondary">Wave {idx + 1}:</Text>{" "}
                  <Text>{wave.join(", ")}</Text>
                </div>
              ))}
            </div>
          </div>
        </Space>
      </Modal>
    </>
  );
};
