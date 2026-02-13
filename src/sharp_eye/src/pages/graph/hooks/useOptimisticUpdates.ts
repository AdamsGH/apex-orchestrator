import { useState, useCallback, useRef } from 'react';
import { App } from 'antd';

export interface SubTask {
  id: number;
  title: string;
  description: string;
  status: string;
  dependencies: number[];
  worker_type?: string;
  estimated_tokens?: number;
}

export interface ValidationResult {
  is_valid: boolean;
  errors: string[];
  warnings: string[];
}

interface PendingMutation {
  id: string;
  type: 'update' | 'create' | 'delete' | 'reorder' | 'waves';
  snapshot: { subtasks: SubTask[]; waves: number[][] };
  timestamp: number;
}

interface OptimisticState {
  subtasks: SubTask[];
  waves: number[][];
  pendingMutations: Map<string, PendingMutation>;
  validationResult: ValidationResult | null;
}

interface UseOptimisticUpdatesProps {
  taskId: string;
  initialSubtasks: SubTask[];
  initialWaves: number[][];
  onMutate: (type: string, data: any) => Promise<any>;
}

export const useOptimisticUpdates = ({
  taskId,
  initialSubtasks,
  initialWaves,
  onMutate,
}: UseOptimisticUpdatesProps) => {
  const { message } = App.useApp();
  const [state, setState] = useState<OptimisticState>({
    subtasks: initialSubtasks,
    waves: initialWaves,
    pendingMutations: new Map(),
    validationResult: null,
  });

  const mutationIdCounter = useRef(0);

  const generateMutationId = useCallback(() => {
    mutationIdCounter.current += 1;
    return `mutation-${Date.now()}-${mutationIdCounter.current}`;
  }, []);

  const createSnapshot = useCallback(
    () => ({
      subtasks: [...state.subtasks],
      waves: state.waves.map((wave) => [...wave]),
    }),
    [state.subtasks, state.waves]
  );

  const applyMutation = useCallback(
    async (
      type: PendingMutation['type'],
      optimisticUpdate: (state: OptimisticState) => OptimisticState,
      apiCall: () => Promise<any>,
      onSuccess?: (state: OptimisticState, response: any) => OptimisticState
    ) => {
      const mutationId = generateMutationId();
      const snapshot = createSnapshot();

      console.log("applyMutation: starting", { type, mutationId });

      // Apply optimistic update
      setState((prev) => {
        const updated = optimisticUpdate(prev);
        const newPendingMutations = new Map(prev.pendingMutations);
        newPendingMutations.set(mutationId, {
          id: mutationId,
          type,
          snapshot,
          timestamp: Date.now(),
        });
        const result = {
          ...updated,
          pendingMutations: newPendingMutations,
        };
        console.log("applyMutation: state updated", {
          type,
          mutationId,
          subtasksCount: result.subtasks.length,
        });
        return result;
      });

      try {
        // Call backend API
        const response = await apiCall();

        // On success: remove from pending mutations and apply server response
        setState((prev) => {
          const newPendingMutations = new Map(prev.pendingMutations);
          newPendingMutations.delete(mutationId);
          console.log("applyMutation: success", { type, mutationId, response });
          
          let finalState = {
            ...prev,
            pendingMutations: newPendingMutations,
          };
          
          // Apply onSuccess callback if provided (e.g., to replace optimistic ID)
          if (onSuccess) {
            finalState = onSuccess(finalState, response);
          }
          
          return finalState;
        });
        
        return response;
      } catch (error) {
        // On error: rollback from snapshot
        setState((prev) => {
          const newPendingMutations = new Map(prev.pendingMutations);
          newPendingMutations.delete(mutationId);
          console.log("applyMutation: error, rolling back", { type, mutationId });
          return {
            ...prev,
            ...snapshot,
            pendingMutations: newPendingMutations,
          };
        });

        message.error({
          content: `Failed to ${type}: ${error instanceof Error ? error.message : 'Unknown error'}`,
          duration: 5,
          onClick: () => {
            // Retry option
            applyMutation(type, optimisticUpdate, apiCall, onSuccess);
          },
        });

        throw error;
      }
    },
    [generateMutationId, createSnapshot]
  );

  const updateSubtask = useCallback(
    async (subtaskId: number, updates: Partial<SubTask>) => {
      console.log("useOptimisticUpdates.updateSubtask called", {
        subtaskId,
        updates,
      });
      
      await applyMutation(
        'update',
        (prev) => {
          const updated = {
            ...prev,
            subtasks: prev.subtasks.map((st) =>
              st.id === subtaskId ? { ...st, ...updates } : st
            ),
          };
          console.log("useOptimisticUpdates: optimistic update applied", {
            subtaskId,
            newSubtasks: updated.subtasks,
          });
          return updated;
        },
        () => onMutate('update', { subtaskId, updates })
      );
    },
    [applyMutation, onMutate]
  );

  const createSubtask = useCallback(
    async (subtask: Omit<SubTask, 'id'>, providedTempId?: number) => {
      const tempId = providedTempId ?? -Date.now(); // Use provided tempId or generate new one
      console.log("[DEBUG] createSubtask: creating with tempId", { tempId, providedTempId, subtask });
      console.log("[DEBUG] createSubtask: current subtasks before creation", {
        subtaskIds: state.subtasks.map(st => st.id),
        count: state.subtasks.length
      });
      
      const response = await applyMutation(
        'create',
        (prev) => {
          // Add subtask to the subtasks array
          const newSubtasks = [...prev.subtasks, { ...subtask, id: tempId }];
          
          // Add subtask to waves: if waves are empty, create first wave; otherwise add to first wave
          let newWaves: number[][];
          if (prev.waves.length === 0) {
            // Create first wave with the new subtask
            newWaves = [[tempId]];
          } else {
            // Add to the first wave
            newWaves = prev.waves.map((wave, index) =>
              index === 0 ? [...wave, tempId] : wave
            );
          }
          
          const updated = {
            ...prev,
            subtasks: newSubtasks,
            waves: newWaves,
          };
          console.log("[DEBUG] createSubtask: optimistic update", {
            tempId,
            subtasksCount: updated.subtasks.length,
            subtaskIds: updated.subtasks.map(st => st.id),
            wavesCount: updated.waves.length,
            tempIdInWaves: updated.waves.some(w => w.includes(tempId)),
          });
          return updated;
        },
        () => onMutate('create', { ...subtask, tempId }),
        (state, response) => {
          // Replace optimistic ID with real ID from server
          // Handle double-wrapped response from refine: response.data.data.id
          const realId = response?.data?.data?.id ?? response?.data?.id ?? response?.id;
          console.log("[DEBUG] createSubtask: replacing tempId with realId", {
            tempId,
            realId,
            responseData: response,
            subtasksBeforeReplacement: state.subtasks.map(st => st.id)
          });
          
          if (!realId || realId < 0) {
            console.warn("[DEBUG] createSubtask: no valid real ID in response", response);
            return state;
          }
          
          const updatedState = {
            ...state,
            subtasks: state.subtasks.map((st) =>
              st.id === tempId ? { ...st, id: realId } : st
            ),
            waves: state.waves.map((wave) =>
              wave.map((id) => (id === tempId ? realId : id))
            ),
          };
          
          console.log("[DEBUG] createSubtask: state after ID replacement", {
            tempId,
            realId,
            subtasksAfterReplacement: updatedState.subtasks.map(st => st.id),
            subtasksWithRealId: updatedState.subtasks.filter(st => st.id === realId),
            wavesContainingRealId: updatedState.waves.filter(w => w.includes(realId)),
            wavesContainingTempId: updatedState.waves.filter(w => w.includes(tempId)),
          });
          
          return updatedState;
        }
      );
      
      // Extract and return the real ID
      // Handle double-wrapped response from refine: response.data.data.id
      const realId = response?.data?.data?.id ?? response?.data?.id ?? response?.id;
      console.log("[DEBUG] createSubtask: returning realId", { realId, response });
      return realId;
    },
    [applyMutation, onMutate]
  );

  const deleteSubtask = useCallback(
    async (subtaskId: number) => {
      await applyMutation(
        'delete',
        (prev) => ({
          ...prev,
          subtasks: prev.subtasks.filter((st) => st.id !== subtaskId),
          waves: prev.waves.map((wave) => wave.filter((id) => id !== subtaskId)),
        }),
        () => onMutate('delete', { subtaskId })
      );
    },
    [applyMutation, onMutate]
  );

  const updateWaves = useCallback(
    async (newWaves: number[][]) => {
      await applyMutation(
        'waves',
        (prev) => ({
          ...prev,
          waves: newWaves,
        }),
        () => onMutate('waves', { waves: newWaves })
      );
    },
    [applyMutation, onMutate]
  );

  const rollback = useCallback((mutationId: string) => {
    setState((prev) => {
      const mutation = prev.pendingMutations.get(mutationId);
      if (!mutation) return prev;

      const newPendingMutations = new Map(prev.pendingMutations);
      newPendingMutations.delete(mutationId);

      return {
        ...prev,
        ...mutation.snapshot,
        pendingMutations: newPendingMutations,
      };
    });
  }, []);

  const confirmAll = useCallback(() => {
    setState((prev) => ({
      ...prev,
      pendingMutations: new Map(),
    }));
  }, []);

  const hasPendingMutations = state.pendingMutations.size > 0;

  return {
    state,
    updateSubtask,
    createSubtask,
    deleteSubtask,
    updateWaves,
    hasPendingMutations,
    rollback,
    confirmAll,
  };
};
