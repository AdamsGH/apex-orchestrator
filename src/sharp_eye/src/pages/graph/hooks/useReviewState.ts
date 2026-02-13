import React, { useState, useCallback, createContext, useContext, ReactNode } from "react";
import { useCustomMutation, useInvalidate } from "@refinedev/core";
import { App } from "antd";
import { useOptimisticUpdates } from "./useOptimisticUpdates";

interface SubTaskUpdateData {
  id: number;
  description?: string;
  files?: string[];
  read_files?: string[];
  depends_on?: number[];
  model?: string;
}

interface SubTaskCreateData {
  description: string;
  files?: string[];
  read_files?: string[];
  depends_on?: number[];
  model?: string;
}

interface WavesUpdateData {
  waves: number[][];
}

interface ApprovalDecision {
  approved: boolean;
  reason?: string;
}

interface UseReviewStateProps {
  runId: string | undefined;
  initialSubtasks?: any[];
  initialWaves?: number[][];
  enableOptimistic?: boolean;
}

export const useReviewState = (
  runIdOrProps: string | undefined | UseReviewStateProps
) => {
  // Support both old and new API
  const props = typeof runIdOrProps === 'string' || runIdOrProps === undefined
    ? { runId: runIdOrProps, enableOptimistic: true }
    : runIdOrProps;

  const { runId, initialSubtasks = [], initialWaves = [], enableOptimistic = true } = props;

  const [editMode, setEditMode] = useState(false);
  const [selectedSubtask, setSelectedSubtask] = useState<number | null>(null);
  const invalidate = useInvalidate();
  const { message } = App.useApp();

  // Update subtask mutation
  const { mutate: updateSubtaskMutation, isLoading: isUpdating } = useCustomMutation();

  // Create subtask mutation
  const { mutate: createSubtaskMutation, isLoading: isCreating } = useCustomMutation();

  // Delete subtask mutation
  const { mutate: deleteSubtaskMutation, isLoading: isDeleting } = useCustomMutation();

  // Update waves mutation
  const { mutate: updateWavesMutation, isLoading: isUpdatingWaves } = useCustomMutation();

  // Approve/reject mutation
  const { mutate: approvePlan, isLoading: isApproving } = useCustomMutation();

  // Optimistic updates wrapper
  const onMutate = useCallback(async (type: string, data: any) => {
    return new Promise<any>((resolve, reject) => {
      switch (type) {
        case 'update':
          updateSubtaskMutation(
            {
              url: `/api/tasks/${runId}/subtasks/${data.subtaskId}`,
              method: "put",
              values: data.updates,
            },
            {
              onSuccess: (response: any) => {
                console.log("Update subtask onSuccess - calling invalidate");
                invalidate({ resource: "graph", invalidates: ["list"] });
                resolve(response);
              },
              onError: (error: any) => {
                reject(error);
              },
            }
          );
          break;
        case 'create':
          const { tempId, ...cleanData } = data;
          createSubtaskMutation(
            {
              url: `/api/tasks/${runId}/subtasks`,
              method: "post",
              values: cleanData,
            },
            {
              onSuccess: (response: any) => {
                console.log("Create subtask success - full response:", response);
                console.log("Create subtask success - response.data:", response?.data);
                console.log("Create subtask success - response.data.id:", response?.data?.id);
                console.log("Create subtask success - response.id:", response?.id);
                console.log("Create subtask success - response keys:", Object.keys(response || {}));
                resolve(response);
              },
              onError: (error: any) => {
                console.error("Create subtask error:", error);
                reject(error);
              },
            }
          );
          break;
        case 'delete':
          deleteSubtaskMutation(
            {
              url: `/api/tasks/${runId}/subtasks/${data.subtaskId}`,
              method: "delete",
              values: {},
            },
            {
              onSuccess: (response: any) => {
                console.log("Delete subtask success:", response);
                if (runId) {
                  console.log("Delete subtask onSuccess - calling invalidate");
                  invalidate({ resource: "graph", invalidates: ["list"] });
                }
                resolve(response);
              },
              onError: (error: any) => {
                console.error("Delete subtask error:", error);
                reject(error);
              },
            }
          );
          break;
        case 'waves':
          updateWavesMutation(
            {
              url: `/api/tasks/${runId}/waves`,
              method: "put",
              values: data,
            },
            {
              onSuccess: (response: any) => {
                console.log("Update waves success:", response);
                if (runId) {
                  console.log("Update waves onSuccess - calling invalidate");
                  invalidate({ resource: "graph", invalidates: ["list"] });
                }
                resolve(response);
              },
              onError: (error: any) => {
                console.error("Update waves error:", error);
                reject(error);
              },
            }
          );
          break;
        default:
          reject(new Error(`Unknown mutation type: ${type}`));
      }
    });
  }, [runId, updateSubtaskMutation, createSubtaskMutation, deleteSubtaskMutation, updateWavesMutation, invalidate]);

  const optimistic = useOptimisticUpdates({
    taskId: runId || '',
    initialSubtasks,
    initialWaves,
    onMutate,
  });

  const handleUpdateSubtask = useCallback(async (data: SubTaskUpdateData) => {
    const { id, ...updates } = data;
    
    if (enableOptimistic) {
      try {
        await optimistic.updateSubtask(id, updates);
        message.success("Subtask updated successfully");
      } catch (error: any) {
        // Error already handled by optimistic hook
      }
    } else {
      updateSubtaskMutation(
        {
          url: `/api/tasks/${runId}/subtasks/${id}`,
          method: "put",
          values: updates,
        },
        {
          onSuccess: (data: any) => {
            console.log("Update subtask success:", data);
            message.success("Subtask updated successfully");
            if (runId) {
              console.log("handleUpdateSubtask onSuccess - calling invalidate");
              invalidate({ resource: "graph", invalidates: ["list"] });
            }
          },
          onError: (error: any) => {
            console.error("Update subtask error:", error);
            message.error(error?.message || "Failed to update subtask");
          },
        }
      );
    }
  }, [enableOptimistic, optimistic, updateSubtaskMutation, runId, invalidate, message]);

  const handleCreateSubtask = useCallback(async (data: SubTaskCreateData, tempId?: number) => {
    if (enableOptimistic) {
      try {
        const realId = await optimistic.createSubtask(data, tempId);
        message.success("Subtask created successfully");
        return realId;
      } catch (error: any) {
        // Error already handled by optimistic hook
      }
    } else {
      createSubtaskMutation(
        {
          url: `/api/tasks/${runId}/subtasks`,
          method: "post",
          values: data,
        },
        {
          onSuccess: (data: any) => {
            console.log("Create subtask success:", data);
            message.success("Subtask created successfully");
            // Removed invalidate call - optimistic updates already handle state refresh
          },
          onError: (error: any) => {
            console.error("Create subtask error:", error);
            message.error(error?.message || "Failed to create subtask");
          },
        }
      );
    }
  }, [enableOptimistic, optimistic, createSubtaskMutation, runId, invalidate]);

  const handleDeleteSubtask = useCallback(async (subtaskId: number) => {
    if (enableOptimistic) {
      try {
        await optimistic.deleteSubtask(subtaskId);
        message.success("Subtask deleted successfully");
      } catch (error: any) {
        // Error already handled by optimistic hook
      }
    } else {
      deleteSubtaskMutation(
        {
          url: `/api/tasks/${runId}/subtasks/${subtaskId}`,
          method: "delete",
          values: {},
        },
        {
          onSuccess: (data: any) => {
            console.log("Delete subtask success:", data);
            message.success("Subtask deleted successfully");
            if (runId) {
              invalidate({ resource: "graph", invalidates: ["list"] });
            }
          },
          onError: (error: any) => {
            console.error("Delete subtask error:", error);
            message.error(error?.message || "Failed to delete subtask");
          },
        }
      );
    }
  }, [enableOptimistic, optimistic, deleteSubtaskMutation, runId, invalidate]);

  const handleUpdateWaves = useCallback(async (data: WavesUpdateData) => {
    if (enableOptimistic) {
      try {
        await optimistic.updateWaves(data.waves);
        message.success("Waves reorganized successfully");
      } catch (error: any) {
        // Error already handled by optimistic hook
      }
    } else {
      updateWavesMutation(
        {
          url: `/api/tasks/${runId}/waves`,
          method: "put",
          values: data,
        },
        {
          onSuccess: (data: any) => {
            console.log("Update waves success:", data);
            message.success("Waves reorganized successfully");
            if (runId) {
              invalidate({ resource: "graph", invalidates: ["list"] });
            }
          },
          onError: (error: any) => {
            console.error("Update waves error:", error);
            message.error(error?.message || "Failed to update waves");
          },
        }
      );
    }
  }, [enableOptimistic, optimistic, updateWavesMutation, runId, invalidate]);

  const handleApprovePlan = (decision: ApprovalDecision) => {
    approvePlan(
      {
        url: `/api/tasks/${runId}/approve`,
        method: "post",
        values: decision,
      },
      {
        onSuccess: (data: any) => {
          console.log("Approve plan success:", data);
          if (decision.approved) {
            message.success("Plan approved! Execution started.");
          } else {
            message.warning("Plan rejected.");
          }
          if (runId) {
            invalidate({ resource: "graph", invalidates: ["list"] });
          }
        },
        onError: (error: any) => {
          console.error("Approve plan error:", error);
          message.error(error?.message || "Failed to process approval");
        },
      }
    );
  };

  return {
    // State
    editMode,
    setEditMode,
    selectedSubtask,
    setSelectedSubtask,

    // Mutations
    updateSubtask: handleUpdateSubtask,
    createSubtask: handleCreateSubtask,
    deleteSubtask: handleDeleteSubtask,
    updateWaves: handleUpdateWaves,
    approvePlan: handleApprovePlan,

    // Loading states
    isUpdating,
    isCreating,
    isDeleting,
    isUpdatingWaves,
    isApproving,

    // Optimistic state (only when enabled)
    ...(enableOptimistic && {
      optimisticState: optimistic.state,
      hasPendingMutations: optimistic.hasPendingMutations,
      rollback: optimistic.rollback,
      confirmAll: optimistic.confirmAll,
    }),
  };
};

// Context for global state synchronization
interface ReviewStateContextValue {
  runId: string | undefined;
  reviewState: ReturnType<typeof useReviewState>;
}

const ReviewStateContext = createContext<ReviewStateContextValue | null>(null);

// Provider component
interface ReviewStateProviderProps {
  runId: string | undefined;
  initialSubtasks?: any[];
  initialWaves?: number[][];
  enableOptimistic?: boolean;
  children: ReactNode;
}

export const ReviewStateProvider: React.FC<ReviewStateProviderProps> = ({
  runId,
  initialSubtasks = [],
  initialWaves = [],
  enableOptimistic = true,
  children,
}) => {
  const reviewState = useReviewState({
    runId,
    initialSubtasks,
    initialWaves,
    enableOptimistic,
  });

  return React.createElement(
    ReviewStateContext.Provider,
    { value: { runId, reviewState } },
    children
  );
};

// Hook to use the context
export const useReviewStateContext = () => {
  const context = useContext(ReviewStateContext);
  if (!context) {
    throw new Error("useReviewStateContext must be used within ReviewStateProvider");
  }
  return context.reviewState;
};
