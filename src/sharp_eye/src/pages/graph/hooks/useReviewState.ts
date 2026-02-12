import { useState } from "react";
import { useCustomMutation, useInvalidate } from "@refinedev/core";
import { message } from "antd";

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

export const useReviewState = (runId: string | undefined) => {
  const [editMode, setEditMode] = useState(false);
  const [selectedSubtask, setSelectedSubtask] = useState<number | null>(null);
  const invalidate = useInvalidate();

  // Update subtask mutation
  const { mutate: updateSubtask, isLoading: isUpdating } = useCustomMutation();

  // Create subtask mutation
  const { mutate: createSubtask, isLoading: isCreating } = useCustomMutation();

  // Delete subtask mutation
  const { mutate: deleteSubtask, isLoading: isDeleting } = useCustomMutation();

  // Update waves mutation
  const { mutate: updateWaves, isLoading: isUpdatingWaves } = useCustomMutation();

  // Approve/reject mutation
  const { mutate: approvePlan, isLoading: isApproving } = useCustomMutation();

  const handleUpdateSubtask = (data: SubTaskUpdateData) => {
    const { id, ...updates } = data;
    updateSubtask(
      {
        url: `/api/tasks/${runId}/subtasks/${id}`,
        method: "put",
        values: updates,
      },
      {
        onSuccess: () => {
          message.success("Subtask updated successfully");
          invalidate({ resource: "graph", id: runId });
        },
        onError: (error: any) => {
          message.error(error?.message || "Failed to update subtask");
        },
      }
    );
  };

  const handleCreateSubtask = (data: SubTaskCreateData) => {
    createSubtask(
      {
        url: `/api/tasks/${runId}/subtasks`,
        method: "post",
        values: data,
      },
      {
        onSuccess: () => {
          message.success("Subtask created successfully");
          invalidate({ resource: "graph", id: runId });
        },
        onError: (error: any) => {
          message.error(error?.message || "Failed to create subtask");
        },
      }
    );
  };

  const handleDeleteSubtask = (subtaskId: number) => {
    deleteSubtask(
      {
        url: `/api/tasks/${runId}/subtasks/${subtaskId}`,
        method: "delete",
        values: {},
      },
      {
        onSuccess: () => {
          message.success("Subtask deleted successfully");
          invalidate({ resource: "graph", id: runId });
        },
        onError: (error: any) => {
          message.error(error?.message || "Failed to delete subtask");
        },
      }
    );
  };

  const handleUpdateWaves = (data: WavesUpdateData) => {
    updateWaves(
      {
        url: `/api/tasks/${runId}/waves`,
        method: "put",
        values: data,
      },
      {
        onSuccess: () => {
          message.success("Waves reorganized successfully");
          invalidate({ resource: "graph", id: runId });
        },
        onError: (error: any) => {
          message.error(error?.message || "Failed to update waves");
        },
      }
    );
  };

  const handleApprovePlan = (decision: ApprovalDecision) => {
    approvePlan(
      {
        url: `/api/tasks/${runId}/approve`,
        method: "post",
        values: decision,
      },
      {
        onSuccess: () => {
          if (decision.approved) {
            message.success("Plan approved! Execution started.");
          } else {
            message.warning("Plan rejected.");
          }
          invalidate({ resource: "graph", id: runId });
        },
        onError: (error: any) => {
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
  };
};
