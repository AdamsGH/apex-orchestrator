import { useState, useMemo } from "react";
import { Empty, Typography } from "antd";
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  DragEndEvent,
} from "@dnd-kit/core";
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { SubTaskItem } from "./SubTaskItem";
import { SubTaskFilters, FilterState } from "./SubTaskFilters";
import { ValidationResult } from "../hooks/useClientValidation";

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

interface SubTaskListProps {
  subtasks: SubTask[];
  validationResult: ValidationResult;
  onReorder: (reorderedSubtasks: SubTask[]) => void;
  selectedSubtaskId?: number;
  onSelectSubtask: (id: number) => void;
  onDeleteSubtask?: (id: number) => void;
}

export const SubTaskList: React.FC<SubTaskListProps> = ({
  subtasks,
  validationResult,
  onReorder,
  selectedSubtaskId,
  onSelectSubtask,
  onDeleteSubtask,
}) => {
  const [filters, setFilters] = useState<FilterState>({
    search: "",
    type: "all",
  });

  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  // Get subtask IDs that have errors
  const subtasksWithErrors = useMemo(() => {
    const errorIds = new Set<number>();
    validationResult.errors.forEach((error) => {
      error.subtaskIds.forEach((id) => errorIds.add(id));
    });
    return errorIds;
  }, [validationResult.errors]);

  // Get subtask IDs that have warnings
  const subtasksWithWarnings = useMemo(() => {
    const warningIds = new Set<number>();
    validationResult.warnings.forEach((warning) => {
      warning.subtaskIds.forEach((id) => warningIds.add(id));
    });
    return warningIds;
  }, [validationResult.warnings]);

  // Filter subtasks based on current filters
  const filteredSubtasks = useMemo(() => {
    let filtered = [...subtasks];

    // Apply search filter
    if (filters.search) {
      const searchLower = filters.search.toLowerCase();
      filtered = filtered.filter((st) =>
        st.description.toLowerCase().includes(searchLower)
      );
    }

    // Apply type filter
    switch (filters.type) {
      case "has_errors":
        filtered = filtered.filter((st) => subtasksWithErrors.has(st.id));
        break;
      case "has_warnings":
        filtered = filtered.filter((st) => subtasksWithWarnings.has(st.id));
        break;
      case "no_deps":
        filtered = filtered.filter((st) => st.depends_on.length === 0);
        break;
      case "many_deps":
        filtered = filtered.filter((st) => st.depends_on.length >= 3);
        break;
      case "all":
      default:
        // No additional filtering
        break;
    }

    return filtered;
  }, [subtasks, filters, subtasksWithErrors, subtasksWithWarnings]);

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;

    if (over && active.id !== over.id) {
      const oldIndex = subtasks.findIndex((st) => st.id === active.id);
      const newIndex = subtasks.findIndex((st) => st.id === over.id);

      const reordered = arrayMove(subtasks, oldIndex, newIndex);
      onReorder(reordered);
    }
  };

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column" }}>
      {/* Filters */}
      <SubTaskFilters
        onFilterChange={setFilters}
        errorCount={subtasksWithErrors.size}
        warningCount={subtasksWithWarnings.size}
      />

      {/* Subtask List */}
      <div style={{ flex: 1, overflowY: "auto", paddingRight: 8 }}>
        {filteredSubtasks.length === 0 ? (
          <Empty
            description={
              filters.search || filters.type !== "all"
                ? "No subtasks match the current filters"
                : "No subtasks available"
            }
          />
        ) : (
          <>
            <Text type="secondary" style={{ marginBottom: 8, display: "block" }}>
              Showing {filteredSubtasks.length} of {subtasks.length} subtasks
            </Text>

            <DndContext
              sensors={sensors}
              collisionDetection={closestCenter}
              onDragEnd={handleDragEnd}
            >
              <SortableContext
                items={filteredSubtasks.map((st) => st.id)}
                strategy={verticalListSortingStrategy}
              >
                {filteredSubtasks.map((subtask) => (
                  <SubTaskItem
                    key={subtask.id}
                    subtask={subtask}
                    isSelected={subtask.id === selectedSubtaskId}
                    onSelect={onSelectSubtask}
                    onDelete={onDeleteSubtask}
                    hasError={subtasksWithErrors.has(subtask.id)}
                  />
                ))}
              </SortableContext>
            </DndContext>
          </>
        )}
      </div>
    </div>
  );
};
