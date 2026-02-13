import { useState, useEffect, useMemo, useRef } from "react";
import { Modal, Tabs, Button, Space, Tooltip, App } from "antd";
import {
  SaveOutlined,
  CloseOutlined,
  DeleteOutlined,
  UndoOutlined,
  RedoOutlined,
  PlusOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import { SubTaskList } from "./SubTaskList";
import { ValidationPreview } from "./ValidationPreview";
import { SubTaskEditor } from "./SubTaskEditor";
import { SuggestionsPreview, SuggestionsResponse, Suggestion } from "./SuggestionsPreview";
import { useClientValidation } from "../hooks/useClientValidation";
import { useKeyboardShortcuts, ShortcutConfig } from "../hooks/useKeyboardShortcuts";
import { useUndoHistory, HistoryEntry } from "../hooks/useUndoHistory";
import { useReviewStateContext, ReviewStateProvider } from "../hooks/useReviewState";

const { TabPane } = Tabs;

interface SubTask {
  id: number;
  description: string;
  files: string[];
  read_files: string[];
  depends_on: number[];
  model: string;
  status: string;
}

interface SubTaskModalProps {
  visible: boolean;
  onClose: () => void;
  runId: string;
  subtasks: SubTask[];
  waves: number[][];
  onSave?: (subtasks: SubTask[], waves: number[][]) => void;
}

// Internal component that uses the context
const SubTaskModalContent: React.FC<Omit<SubTaskModalProps, 'subtasks' | 'waves'> & { initialSubtasks: SubTask[], initialWaves: number[][] }> = ({
  visible,
  onClose,
  runId,
  initialSubtasks,
  initialWaves,
  onSave,
}) => {
  const { message, modal } = App.useApp();
  const [selectedSubtaskId, setSelectedSubtaskId] = useState<number | undefined>();
  const [activeTab, setActiveTab] = useState("edit");
  const [hasChanges, setHasChanges] = useState(false);
  const [suggestionsVisible, setSuggestionsVisible] = useState(false);
  const [suggestions, setSuggestions] = useState<SuggestionsResponse | null>(null);
  const [loadingSuggestions, setLoadingSuggestions] = useState(false);
  
  // Track the newly created subtask ID
  const newSubtaskIdRef = useRef<number | null>(null);
  
  // Use review state from context for global synchronization
  const reviewState = useReviewStateContext();
  
  // Get current subtasks and waves from optimistic state
  const subtasks = useMemo(
    () => reviewState.optimisticState?.subtasks || initialSubtasks,
    [reviewState.optimisticState?.subtasks, initialSubtasks]
  );
  
  const waves = useMemo(
    () => reviewState.optimisticState?.waves || initialWaves,
    [reviewState.optimisticState?.waves, initialWaves]
  );

  // Undo/redo history
  const { push, undo, redo, canUndo, canRedo, clear } = useUndoHistory({
    maxEntries: 50,
    onUndo: async (entry: HistoryEntry) => {
      // Sync with backend when undo is triggered
      if (onSave) {
        await onSave(entry.subtasks, entry.waves);
      }
    },
    onRedo: async (entry: HistoryEntry) => {
      // Sync with backend when redo is triggered
      if (onSave) {
        await onSave(entry.subtasks, entry.waves);
      }
    },
  });

  // Initialize history when modal opens
  useEffect(() => {
    if (visible) {
      setHasChanges(false);
      
      // Initialize history with current state
      push({
        subtasks: initialSubtasks,
        waves: initialWaves,
        timestamp: Date.now(),
        label: 'Initial state',
      });
    }
  }, [visible, initialSubtasks, initialWaves, push]);

  // Clear history on modal close
  useEffect(() => {
    if (!visible) {
      clear();
    }
  }, [visible, clear]);

  // Auto-select newly created subtask when it gets a real ID
  useEffect(() => {
    // If we have a tracked new subtask ID
    if (newSubtaskIdRef.current !== null && !selectedSubtaskId) {
      console.log('[DEBUG] Auto-select effect triggered');
      console.log('[DEBUG] newSubtaskIdRef.current:', newSubtaskIdRef.current);
      console.log('[DEBUG] activeTab:', activeTab);
      console.log('[DEBUG] selectedSubtaskId:', selectedSubtaskId);
      console.log('[DEBUG] All subtask IDs in state:', subtasks.map(st => st.id));
      
      const trackedId = newSubtaskIdRef.current;
      
      // Check if this is a positive ID (real ID from server)
      if (trackedId > 0) {
        // Real ID - check if it exists in subtasks
        const subtaskExists = subtasks.find(st => st.id === trackedId);
        if (subtaskExists) {
          console.log('[DEBUG] Real ID found in subtasks, selecting:', trackedId);
          setSelectedSubtaskId(trackedId);
          setActiveTab('details'); // Switch to details tab
          newSubtaskIdRef.current = null;
        } else {
          console.log('[DEBUG] Real ID not yet in subtasks, waiting:', trackedId);
        }
      } else {
        // Negative ID (temp ID) - wait for replacement
        const tempSubtask = subtasks.find(st => st.id === trackedId);
        if (tempSubtask) {
          console.log('[DEBUG] Waiting for temp ID to be replaced:', trackedId);
        } else {
          console.log('[DEBUG] Temp ID was replaced, finding new subtask');
          // Find the newest subtask (highest positive ID)
          const newSubtasks = subtasks.filter(st => st.id > 0);
          if (newSubtasks.length > 0) {
            const maxId = Math.max(...newSubtasks.map(st => st.id));
            console.log('[DEBUG] Selecting new subtask with max ID:', maxId);
            setSelectedSubtaskId(maxId);
            setActiveTab('details'); // Switch to details tab
            newSubtaskIdRef.current = null;
          }
        }
      }
    } else {
      console.log('[DEBUG] Auto-select effect conditions not met:', {
        hasRef: newSubtaskIdRef.current !== null,
        noSelected: !selectedSubtaskId
      });
    }
  }, [subtasks, selectedSubtaskId, activeTab]);

  // Validate current state
  const validationResult = useClientValidation(subtasks, waves);

  const handleReorder = (reorderedSubtasks: SubTask[]) => {
    // Push to history before making changes
    push({
      subtasks,
      waves,
      timestamp: Date.now(),
      label: 'Reordered subtasks',
    });
    
    // Update waves to reflect new order
    const oldOrder = subtasks.map(st => st.id);
    const newOrder = reorderedSubtasks.map(st => st.id);
    
    // Remap wave indices based on new order
    const newWaves = waves.map(wave =>
      wave.map(id => {
        const oldIndex = oldOrder.indexOf(id);
        return newOrder[oldIndex];
      })
    );
    
    reviewState.updateWaves({ waves: newWaves });
    setHasChanges(true);
  };

  const handleAddSubtask = async () => {
    const tempId = -Date.now(); // Temporary negative ID
    console.log('[DEBUG] handleAddSubtask: Creating new subtask with tempId:', tempId);
    console.log('[DEBUG] Current subtasks before creation:', subtasks.map(st => st.id));
    
    const newSubtask: SubTask = {
      id: tempId,
      description: 'New subtask',
      files: [],
      read_files: [],
      depends_on: [],
      model: 'haiku',
      status: 'pending',
    };

    // Push to history before making changes
    push({
      subtasks,
      waves,
      timestamp: Date.now(),
      label: 'Added new subtask',
    });

    // Track the temporary ID so we can find the real one later
    newSubtaskIdRef.current = tempId;
    console.log('[DEBUG] Saved tempId to newSubtaskIdRef.current:', newSubtaskIdRef.current);
    
    // Don't set selectedSubtaskId yet - wait for real ID
    setActiveTab('details');

    try {
      console.log('[DEBUG] Calling reviewState.createSubtask with tempId:', tempId);
      const realId = await reviewState.createSubtask({
        description: newSubtask.description,
        files: newSubtask.files,
        read_files: newSubtask.read_files,
        depends_on: newSubtask.depends_on,
        model: newSubtask.model,
      }, tempId);
      
      console.log('[DEBUG] createSubtask completed successfully');
      console.log('[DEBUG] Received realId from createSubtask:', realId);
      
      // Store realId in ref - useEffect will handle selection after state updates
      if (realId && realId > 0) {
        newSubtaskIdRef.current = realId;
        console.log('[DEBUG] Stored realId in ref for auto-selection:', realId);
      }
    } catch (error) {
      // Error already handled by reviewState
      // On error, go back to edit tab and clear the ref
      console.log('[DEBUG] createSubtask failed:', error);
      setActiveTab('edit');
      newSubtaskIdRef.current = null;
    }
    
    setHasChanges(true);
  };

  const handleDeleteSelected = (id?: number) => {
    const subtaskId = id ?? selectedSubtaskId;
    if (!subtaskId) return;

    modal.confirm({
      title: 'Delete Subtask?',
      content: 'This action cannot be undone.',
      okText: 'Delete',
      okType: 'danger',
      cancelText: 'Cancel',
      onOk: () => {
        // Push to history before making changes
        push({
          subtasks,
          waves,
          timestamp: Date.now(),
          label: `Deleted subtask #${subtaskId}`,
        });

        reviewState.deleteSubtask(subtaskId);
        setSelectedSubtaskId(undefined);
        setActiveTab('edit');
        setHasChanges(true);
      },
    });
  };

  const handleUndo = async () => {
    await undo();
    message.info('Undo applied');
  };

  const handleRedo = async () => {
    await redo();
    message.info('Redo applied');
  };

  const handleSaveAll = async () => {
    if (!validationResult.isValid) {
      message.error("Cannot save: validation errors must be fixed first");
      setActiveTab("validation");
      return;
    }

    try {
      // Confirm all pending mutations
      if (reviewState.confirmAll) {
        reviewState.confirmAll();
      }
      
      // Call onSave callback if provided
      if (onSave) {
        await onSave(subtasks, waves);
      }

      message.success("Changes saved successfully");
      setHasChanges(false);
      onClose();
    } catch (error) {
      message.error("Failed to save changes");
      console.error("Save error:", error);
    }
  };

  const handleDiscard = () => {
    modal.confirm({
      title: "Discard Changes?",
      content: "All unsaved changes will be lost. This action cannot be undone.",
      okText: "Yes, Discard",
      okType: "danger",
      cancelText: "Cancel",
      onOk: () => {
        // Rollback all pending mutations
        if (reviewState.rollback && reviewState.optimisticState?.pendingMutations) {
          reviewState.optimisticState.pendingMutations.forEach((mutation) => {
            reviewState.rollback(mutation.id);
          });
        }
        setHasChanges(false);
        onClose();
      },
    });
  };

  const handleGetSuggestions = async () => {
    setLoadingSuggestions(true);
    try {
      const response = await fetch(`/api/tasks/${runId}/suggestions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          types: ["fix_deps", "optimize_waves", "split_subtask", "merge_subtasks"],
        }),
      });

      if (!response.ok) {
        throw new Error("Failed to fetch suggestions");
      }

      const data: SuggestionsResponse = await response.json();
      setSuggestions(data);
      setSuggestionsVisible(true);
      message.success(`Generated ${data.suggestions.length} suggestions`);
    } catch (error) {
      message.error("Failed to generate suggestions");
      console.error("Suggestions error:", error);
    } finally {
      setLoadingSuggestions(false);
    }
  };

  const handleApplySuggestion = (suggestion: Suggestion) => {
    const { changes } = suggestion;
    let newSubtasks = [...subtasks];
    let newWaves = [...waves];

    // Apply deletions
    if (changes.delete_subtask_ids.length > 0) {
      changes.delete_subtask_ids.forEach((id) => {
        reviewState.deleteSubtask(id);
      });
      newSubtasks = newSubtasks.filter(
        (st) => !changes.delete_subtask_ids.includes(st.id)
      );
    }

    // Apply updates
    changes.subtask_updates.forEach((update, index) => {
      const subtaskId = changes.delete_subtask_ids[index]; // Assuming 1:1 mapping
      const subtaskIndex = newSubtasks.findIndex((st) => st.id === subtaskId);
      if (subtaskIndex !== -1) {
        newSubtasks[subtaskIndex] = {
          ...newSubtasks[subtaskIndex],
          ...update,
        };
        reviewState.updateSubtask({
          id: subtaskId,
          ...update,
        });
      }
    });

    // Apply new subtasks
    if (changes.new_subtasks.length > 0) {
      const maxId = Math.max(...newSubtasks.map((st) => st.id), 0);
      changes.new_subtasks.forEach((newSt, index) => {
        reviewState.createSubtask({
          description: newSt.description,
          files: newSt.files,
          read_files: newSt.read_files,
          depends_on: newSt.depends_on,
          model: newSt.model,
        });
        newSubtasks.push({
          id: maxId + index + 1,
          description: newSt.description,
          files: newSt.files,
          read_files: newSt.read_files,
          depends_on: newSt.depends_on,
          model: newSt.model,
          status: "pending",
        });
      });
    }

    // Apply new waves
    if (changes.new_waves) {
      newWaves = changes.new_waves;
      reviewState.updateWaves({ waves: newWaves });
    }

    setHasChanges(true);
    
    // Push to history
    push({
      subtasks: newSubtasks,
      waves: newWaves,
      timestamp: Date.now(),
      label: `Applied suggestion: ${suggestion.description}`,
    });

    message.success("Suggestion applied");
  };

  const handleApplyAllSuggestions = () => {
    if (!suggestions) return;

    suggestions.suggestions.forEach((suggestion) => {
      handleApplySuggestion(suggestion);
    });

    setSuggestionsVisible(false);
    message.success(`Applied ${suggestions.suggestions.length} suggestions`);
  };

  const handleClose = () => {
    if (hasChanges) {
      modal.confirm({
        title: "Unsaved Changes",
        content: "You have unsaved changes. Do you want to save before closing?",
        okText: "Save & Close",
        cancelText: "Discard & Close",
        onOk: handleSaveAll,
        onCancel: () => {
          // Rollback all pending mutations
          if (reviewState.rollback && reviewState.optimisticState?.pendingMutations) {
            reviewState.optimisticState.pendingMutations.forEach((mutation) => {
              reviewState.rollback(mutation.id);
            });
          }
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
      action: handleSaveAll,
      description: 'Save all changes',
      context: 'modal',
    },
    {
      key: 'Escape',
      action: handleClose,
      description: 'Close modal',
      context: 'modal',
    },
    {
      key: 'Cmd+N',
      action: handleAddSubtask,
      description: 'Add new subtask',
      context: 'modal',
    },
    {
      key: 'Delete',
      action: handleDeleteSelected,
      description: 'Delete selected subtask',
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

  const selectedSubtask = subtasks.find((st) => st.id === selectedSubtaskId);

  return (
    <Modal
      title="Edit Decomposition Plan"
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
            <Tooltip title="Add New Subtask (Cmd+N)">
              <Button
                icon={<PlusOutlined />}
                onClick={handleAddSubtask}
              >
                Add Subtask
              </Button>
            </Tooltip>
            <Tooltip title="Get AI Suggestions">
              <Button
                icon={<ThunderboltOutlined />}
                onClick={handleGetSuggestions}
                loading={loadingSuggestions}
              >
                Get Suggestions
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
            <Tooltip title="Save All Changes (Cmd+S)">
              <Button
                type="primary"
                icon={<SaveOutlined />}
                onClick={handleSaveAll}
                disabled={!hasChanges || !validationResult.isValid}
              >
                Save All Changes
              </Button>
            </Tooltip>
          </Space>
        </Space>
      }
    >
      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        style={{ height: "100%" }}
        items={[
          {
            key: "edit",
            label: "Edit Subtasks",
            children: (
              <div style={{ height: "calc(90vh - 200px)" }}>
                <SubTaskList
                  subtasks={subtasks}
                  validationResult={validationResult}
                  onReorder={handleReorder}
                  selectedSubtaskId={selectedSubtaskId}
                  onSelectSubtask={setSelectedSubtaskId}
                  onDeleteSubtask={handleDeleteSelected}
                />
              </div>
            ),
          },
          {
            key: "validation",
            label: `Validation ${validationResult.errors.length > 0 ? `(${validationResult.errors.length} errors)` : ""}`,
            children: (
              <div style={{ height: "calc(90vh - 200px)", overflowY: "auto" }}>
                <ValidationPreview validationResult={validationResult} />
              </div>
            ),
          },
          {
            key: "details",
            label: "Details",
            disabled: !selectedSubtask,
            children: selectedSubtask ? (
              <div style={{ height: "calc(90vh - 200px)", overflowY: "auto" }}>
                <SubTaskEditor
                  key={selectedSubtask.id}
                  subtask={selectedSubtask}
                  allSubtasks={subtasks}
                  runId={runId}
                  onClose={() => setActiveTab("edit")}
                  onDelete={handleDeleteSelected}
                />
              </div>
            ) : (
              <div>Select a subtask to view details</div>
            ),
          },
        ]}
      />

      <SuggestionsPreview
        visible={suggestionsVisible}
        suggestions={suggestions}
        onClose={() => setSuggestionsVisible(false)}
        onApply={handleApplySuggestion}
        onApplyAll={handleApplyAllSuggestions}
      />
    </Modal>
  );
};

// Wrapper component that provides the context
export const SubTaskModal: React.FC<SubTaskModalProps> = ({
  visible,
  onClose,
  runId,
  subtasks,
  waves,
  onSave,
}) => {
  return (
    <ReviewStateProvider
      runId={runId}
      initialSubtasks={subtasks}
      initialWaves={waves}
      enableOptimistic={true}
    >
      <SubTaskModalContent
        visible={visible}
        onClose={onClose}
        runId={runId}
        initialSubtasks={subtasks}
        initialWaves={waves}
        onSave={onSave}
      />
    </ReviewStateProvider>
  );
};
