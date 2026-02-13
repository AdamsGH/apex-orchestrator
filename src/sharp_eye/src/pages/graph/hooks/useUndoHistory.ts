import { useState, useCallback } from 'react';

export interface SubTask {
  id: number;
  title: string;
  description: string;
  status: string;
  dependencies: number[];
  worker_type?: string;
  estimated_tokens?: number;
}

export interface HistoryEntry {
  subtasks: SubTask[];
  waves: number[][];
  timestamp: number;
  label: string; // "Updated subtask #3", "Moved #5 to Wave 2"
}

interface UndoHistory {
  past: HistoryEntry[];
  present: HistoryEntry;
  future: HistoryEntry[];
}

interface UseUndoHistoryProps {
  maxEntries?: number;
  onUndo?: (entry: HistoryEntry) => Promise<void>;
  onRedo?: (entry: HistoryEntry) => Promise<void>;
}

export const useUndoHistory = ({
  maxEntries = 50,
  onUndo,
  onRedo,
}: UseUndoHistoryProps = {}) => {
  const [history, setHistory] = useState<UndoHistory>({
    past: [],
    present: {
      subtasks: [],
      waves: [],
      timestamp: Date.now(),
      label: 'Initial state',
    },
    future: [],
  });

  const push = useCallback(
    (entry: HistoryEntry) => {
      setHistory((prev) => {
        const newPast = [...prev.past, prev.present];
        
        // Limit history size
        if (newPast.length > maxEntries) {
          newPast.shift();
        }

        return {
          past: newPast,
          present: entry,
          future: [], // Clear future when new action is performed
        };
      });
    },
    [maxEntries]
  );

  const undo = useCallback(async () => {
    if (history.past.length === 0) return;

    const previous = history.past[history.past.length - 1];
    const newPast = history.past.slice(0, -1);

    setHistory({
      past: newPast,
      present: previous,
      future: [history.present, ...history.future],
    });

    // Trigger API sync if callback provided
    if (onUndo) {
      await onUndo(previous);
    }
  }, [history, onUndo]);

  const redo = useCallback(async () => {
    if (history.future.length === 0) return;

    const next = history.future[0];
    const newFuture = history.future.slice(1);

    setHistory({
      past: [...history.past, history.present],
      present: next,
      future: newFuture,
    });

    // Trigger API sync if callback provided
    if (onRedo) {
      await onRedo(next);
    }
  }, [history, onRedo]);

  const clear = useCallback(() => {
    setHistory((prev) => ({
      past: [],
      present: prev.present,
      future: [],
    }));
  }, []);

  const canUndo = history.past.length > 0;
  const canRedo = history.future.length > 0;

  return {
    push,
    undo,
    redo,
    canUndo,
    canRedo,
    clear,
    history,
    present: history.present, // Expose current state for UI binding
  };
};
