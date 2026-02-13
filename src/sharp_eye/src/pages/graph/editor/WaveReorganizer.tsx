import { useState, useEffect } from "react";
import {
  Modal,
  Button,
  Space,
  Typography,
  Divider,
  Alert,
  Tooltip,
  App,
} from "antd";
import {
  SaveOutlined,
  CloseOutlined,
  DeleteOutlined,
  PlusOutlined,
  UndoOutlined,
  RedoOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import {
  DndContext,
  DragOverlay,
  closestCenter,
  PointerSensor,
  useSensor,
  useSensors,
  DragStartEvent,
  DragOverEvent,
  DragEndEvent,
} from "@dnd-kit/core";
import { WaveLane } from "./WaveLane";
import { SubTaskChip } from "./SubTaskChip";
import { AutoOptimize } from "./AutoOptimize";
import { ValidationPreview } from "./ValidationPreview";
import { useClientValidation } from "../hooks/useClientValidation";
import { useKeyboardShortcuts, ShortcutConfig } from "../hooks/useKeyboardShortcuts";
import { useUndoHistory, HistoryEntry } from "../hooks/useUndoHistory";

const { Title, Text } = Typography;

interface SubTask {
  id: number;
  description: string;
  files: string[];
  read_files: string[];
  depends_on: number[];
  model: string;
  status: string;
}

interface WaveReorganizerProps {
  visible: boolean;
  onClose: () => void;
  taskId: string;
  subtasks: SubTask[];
  waves: number[][];
  onSave?: (waves: number[][]) => void;
}

export const WaveReorganizer: React.FC<WaveReorganizerProps> = ({
  visible,
  onClose,
  taskId,
  subtasks: initialSubtasks,
  waves: initialWaves,
  onSave,
}) => {
  const { message } = App.useApp();
  const [waves, setWaves] = useState<number[][]>(initialWaves);
  const [hasChanges, setHasChanges] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [overWaveIdx, setOverWaveIdx] = useState<number | null>(null);
  const [showAutoOptimize, setShowAutoOptimize] = useState(false);

  // Undo/redo history
  const { push, undo, redo, canUndo, canRedo, clear, present } = useUndoHistory({
    maxEntries: 50,
    onUndo: async (entry: HistoryEntry) => {
      setWaves(entry.waves);
      setHasChanges(true);
      // Sync with backend when undo is triggered
      if (onSave) {
        await onSave(entry.waves);
      }
    },
    onRedo: async (entry: HistoryEntry) => {
      setWaves(entry.waves);
      setHasChanges(true);
      // Sync with backend when redo is triggered
      if (onSave) {
        await onSave(entry.waves);
      }
    },
  });

  // Update local state when props change
  useEffect(() => {
    setWaves(initialWaves);
    setHasChanges(false);
    
    // Initialize history with current state
    push({
      subtasks: initialSubtasks,
      waves: initialWaves,
      timestamp: Date.now(),
      label: 'Initial state',
    });
  }, [initialWaves]);

  // Clear history on modal close
  useEffect(() => {
    if (!visible) {
      clear();
    }
  }, [visible, clear]);

  // Validate current state
  const validationResult = useClientValidation(initialSubtasks, waves);

  // DnD sensors
  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: {
        distance: 8,
      },
    })
  );

  const handleDragStart = (event: DragStartEvent) => {
    setActiveId(event.active.id as string);
  };

  const handleDragOver = (event: DragOverEvent) => {
    const { over } = event;
    if (over && over.id.toString().startsWith("wave-")) {
      const waveIdx = parseInt(over.id.toString().replace("wave-", ""));
      setOverWaveIdx(waveIdx);
    } else {
      setOverWaveIdx(null);
    }
  };

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    setActiveId(null);
    setOverWaveIdx(null);

    if (!over) return;

    // Extract data
    const subtaskId = parseInt(
      active.id.toString().replace("subtask-", "")
    );
    const sourceWaveIdx = (active.data.current as any)?.sourceWaveIdx;
    const targetWaveIdx = parseInt(
      over.id.toString().replace("wave-", "")
    );

    if (sourceWaveIdx === targetWaveIdx) return;

    // Push to history before making changes
    push({
      subtasks: initialSubtasks,
      waves,
      timestamp: Date.now(),
      label: `Moved subtask #${subtaskId} to Wave ${targetWaveIdx + 1}`,
    });

    // Move subtask to new wave
    const newWaves = waves.map((wave, idx) => {
      if (idx === sourceWaveIdx) {
        return wave.filter((id) => id !== subtaskId);
      }
      if (idx === targetWaveIdx) {
        return [...wave, subtaskId];
      }
      return wave;
    });

    setWaves(newWaves);
    setHasChanges(true);
  };

  const handleAddWave = () => {
    // Push to history before making changes
    push({
      subtasks: initialSubtasks,
      waves,
      timestamp: Date.now(),
      label: 'Added new wave',
    });

    setWaves([...waves, []]);
    setHasChanges(true);
  };

  const handleOptimize = (optimizedWaves: number[][]) => {
    // Push to history before making changes
    push({
      subtasks: initialSubtasks,
      waves,
      timestamp: Date.now(),
      label: 'Auto-optimized waves',
    });

    setWaves(optimizedWaves);
    setHasChanges(true);
    setShowAutoOptimize(false);
    message.success("Waves optimized for maximum parallelism");
  };

  const handleUndo = async () => {
    await undo();
    message.info('Undo applied');
  };

  const handleRedo = async () => {
    await redo();
    message.info('Redo applied');
  };

  const handleSave = async () => {
    if (!validationResult.isValid) {
      message.error("Cannot save: validation errors must be fixed first");
      return;
    }

    try {
      if (onSave) {
        await onSave(waves);
      }

      message.success("Wave configuration saved successfully");
      setHasChanges(false);
      onClose();
    } catch (error) {
      message.error("Failed to save wave configuration");
      console.error("Save error:", error);
    }
  };

  const handleDiscard = () => {
    Modal.confirm({
      title: "Discard Changes?",
      content: "All unsaved changes will be lost. This action cannot be undone.",
      okText: "Yes, Discard",
      okType: "danger",
      cancelText: "Cancel",
      onOk: () => {
        setWaves(initialWaves);
        setHasChanges(false);
        onClose();
      },
    });
  };

  const handleClose = () => {
    if (hasChanges) {
      Modal.confirm({
        title: "Unsaved Changes",
        content: "You have unsaved changes. Do you want to save before closing?",
        okText: "Save & Close",
        cancelText: "Discard & Close",
        onOk: handleSave,
        onCancel: () => {
          setWaves(initialWaves);
          setHasChanges(false);
          onClose();
        },
      });
    } else {
      onClose();
    }
  };

  // Keyboard shortcuts
  const shortcuts: ShortcutConfig[] = [
    {
      key: 'Cmd+S',
      action: handleSave,
      description: 'Save changes',
      context: 'modal',
    },
    {
      key: 'Escape',
      action: handleClose,
      description: 'Close modal',
      context: 'modal',
    },
    {
      key: 'Cmd+O',
      action: () => setShowAutoOptimize(true),
      description: 'Open AutoOptimize',
      context: 'modal',
    },
    {
      key: 'Cmd+W',
      action: handleAddWave,
      description: 'Add new wave',
      context: 'modal',
    },
    {
      key: 'Cmd+Z',
      action: handleUndo,
      description: 'Undo',
      context: 'modal',
    },
    {
      key: 'Cmd+Shift+Z',
      action: handleRedo,
      description: 'Redo',
      context: 'modal',
    },
  ];

  useKeyboardShortcuts({ enabled: visible, shortcuts });

  // Get subtasks for each wave
  const getWaveSubtasks = (waveIdx: number): SubTask[] => {
    const waveIds = waves[waveIdx] || [];
    return waveIds
      .map((id) => initialSubtasks.find((st) => st.id === id))
      .filter((st): st is SubTask => st !== undefined);
  };

  // Get active dragging subtask
  const activeSubtask = activeId
    ? initialSubtasks.find(
        (st) => st.id === parseInt(activeId.replace("subtask-", ""))
      )
    : undefined;

  // Calculate parallelism score
  const parallelismScore = waves.length;

  return (
    <Modal
      title="Reorganize Waves"
      open={visible}
      onCancel={handleClose}
      width="90%"
      style={{ top: 20 }}
      styles={{ body: { height: "calc(90vh - 110px)", overflow: "hidden" } }}
      footer={
        <Space style={{ width: '100%', justifyContent: 'space-between' }}>
          <Space>
            <Tooltip title="Undo (Cmd+Z)">
              <Button
                icon={<UndoOutlined />}
                onClick={handleUndo}
                disabled={!canUndo}
              >
                Undo
              </Button>
            </Tooltip>
            <Tooltip title="Redo (Cmd+Shift+Z)">
              <Button
                icon={<RedoOutlined />}
                onClick={handleRedo}
                disabled={!canRedo}
              >
                Redo
              </Button>
            </Tooltip>
            <Tooltip title="Auto-Optimize (Cmd+O)">
              <Button
                icon={<ThunderboltOutlined />}
                onClick={() => setShowAutoOptimize(true)}
              >
                Auto-Optimize
              </Button>
            </Tooltip>
            <Tooltip title="Add New Wave (Cmd+W)">
              <Button
                icon={<PlusOutlined />}
                onClick={handleAddWave}
              >
                Add Wave
              </Button>
            </Tooltip>
          </Space>
          <Space>
            <Button
              icon={<DeleteOutlined />}
              onClick={handleDiscard}
              disabled={!hasChanges}
            >
              Discard Changes
            </Button>
            <Tooltip title="Close (Escape)">
              <Button icon={<CloseOutlined />} onClick={handleClose}>
                Cancel
              </Button>
            </Tooltip>
            <Tooltip title="Save Changes (Cmd+S)">
              <Button
                type="primary"
                icon={<SaveOutlined />}
                onClick={handleSave}
                disabled={!hasChanges || !validationResult.isValid}
              >
                Save Changes
              </Button>
            </Tooltip>
          </Space>
        </Space>
      }
    >
      <Space direction="vertical" style={{ width: "100%" }} size="middle">
        {/* Top Controls */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <Space>
            <AutoOptimize
              subtasks={initialSubtasks}
              waves={waves}
              onOptimize={handleOptimize}
            />
            <Button icon={<PlusOutlined />} onClick={handleAddWave}>
              Add Wave
            </Button>
          </Space>

          <Space>
            <Text type="secondary">Parallelism Score:</Text>
            <Text strong>{parallelismScore} waves</Text>
          </Space>
        </div>

        <Divider style={{ margin: "8px 0" }} />

        {/* Validation Errors */}
        {!validationResult.isValid && (
          <Alert
            type="error"
            message={`${validationResult.errors.length} validation error${validationResult.errors.length !== 1 ? "s" : ""} must be fixed before saving`}
            showIcon
            closable
          />
        )}

        {/* Wave Lanes */}
        <div
          style={{
            height: "calc(90vh - 320px)",
            overflowX: "auto",
            overflowY: "hidden",
          }}
        >
          <DndContext
            sensors={sensors}
            collisionDetection={closestCenter}
            onDragStart={handleDragStart}
            onDragOver={handleDragOver}
            onDragEnd={handleDragEnd}
          >
            <div
              style={{
                display: "flex",
                gap: 16,
                padding: "8px 0",
                minWidth: "min-content",
              }}
            >
              {waves.map((wave, idx) => (
                <WaveLane
                  key={idx}
                  waveIdx={idx}
                  subtasks={getWaveSubtasks(idx)}
                  validationResult={validationResult}
                  isOver={overWaveIdx === idx}
                  wouldViolate={false} // TODO: implement validation check
                />
              ))}
            </div>

            <DragOverlay>
              {activeId && activeSubtask ? (
                <SubTaskChip
                  subtask={activeSubtask}
                  waveIdx={-1}
                  isDragging={true}
                />
              ) : null}
            </DragOverlay>
          </DndContext>
        </div>

        <Divider style={{ margin: "8px 0" }} />

        {/* Validation Preview */}
        <div
          style={{
            minHeight: 150,
            padding: 8,
            backgroundColor: "#1f1f1f",
            borderRadius: 4,
          }}
        >
          <Title level={5} style={{ margin: "0 0 8px 0" }}>
            Validation
          </Title>
          <ValidationPreview validationResult={validationResult} />
        </div>
      </Space>
    </Modal>
  );
};
