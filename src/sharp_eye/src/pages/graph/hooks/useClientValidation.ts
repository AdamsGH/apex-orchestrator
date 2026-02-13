import { useMemo } from "react";

export interface ValidationError {
  type:
    | "cycle"
    | "missing_dep"
    | "self_ref"
    | "wave_order"
    | "file_conflict"
    | "path_security";
  message: string;
  subtaskIds: number[];
  waveIdx?: number;
}

export interface ValidationResult {
  isValid: boolean;
  errors: ValidationError[];
  warnings: ValidationError[];
}

interface SubTask {
  id: number;
  description: string;
  files: string[];
  read_files: string[];
  depends_on: number[];
  model: string;
  status: string;
}

/**
 * Validate subtask dependency graph for correctness.
 * Checks for self-references, invalid dependency IDs, and circular dependencies.
 */
function validateDependencyGraph(subtasks: SubTask[]): ValidationError[] {
  const errors: ValidationError[] = [];

  // Build adjacency list
  const graph = new Map<number, number[]>();
  const allIds = new Set<number>();

  for (const st of subtasks) {
    graph.set(st.id, st.depends_on);
    allIds.add(st.id);
  }

  // Check 1: Self-references
  for (const [stId, deps] of graph.entries()) {
    if (deps.includes(stId)) {
      errors.push({
        type: "self_ref",
        message: `Subtask ${stId} depends on itself`,
        subtaskIds: [stId],
      });
    }
  }

  // Check 2: All dependency IDs exist
  for (const [stId, deps] of graph.entries()) {
    const missing = deps.filter((d) => !allIds.has(d));
    if (missing.length > 0) {
      errors.push({
        type: "missing_dep",
        message: `Subtask ${stId} has invalid dependencies: ${missing.join(", ")} (these subtask IDs don't exist)`,
        subtaskIds: [stId],
      });
    }
  }

  // Check 3: Detect cycles using DFS
  const visited = new Set<number>();
  const recStack = new Set<number>();

  function hasCycle(node: number, path: number[]): boolean {
    visited.add(node);
    recStack.add(node);
    path.push(node);

    const deps = graph.get(node) || [];
    for (const dep of deps) {
      if (!visited.has(dep)) {
        if (hasCycle(dep, path)) {
          return true;
        }
      } else if (recStack.has(dep)) {
        // Found cycle - build error message with path
        const cycleStartIdx = path.indexOf(dep);
        const cycle = [...path.slice(cycleStartIdx), dep];
        const cycleStr = cycle.join(" → ");
        errors.push({
          type: "cycle",
          message: `Circular dependency detected: ${cycleStr}`,
          subtaskIds: cycle,
        });
        return true;
      }
    }

    recStack.delete(node);
    path.pop();
    return false;
  }

  for (const stId of graph.keys()) {
    if (!visited.has(stId)) {
      hasCycle(stId, []);
    }
  }

  return errors;
}

/**
 * Validate wave ordering and structure.
 * Checks for all subtask IDs present, dependencies in earlier waves, and file conflicts.
 */
function validateWaveOrdering(
  waves: number[][],
  subtasks: SubTask[]
): ValidationError[] {
  const errors: ValidationError[] = [];

  // Check 1: All IDs present exactly once
  const allWaveIds = waves.flat();
  const subtaskIds = subtasks.map((st) => st.id);

  // Filter out optimistic IDs (negative numbers) - they haven't been synced with server yet
  const isOptimisticId = (id: number) => id < 0;
  const missing = subtaskIds.filter((id) => !allWaveIds.includes(id) && !isOptimisticId(id));
  const extra = allWaveIds.filter((id) => !subtaskIds.includes(id) && !isOptimisticId(id));
  const duplicates = allWaveIds.filter(
    (id, idx) => allWaveIds.indexOf(id) !== idx && !isOptimisticId(id)
  );

  console.log("validateWaveOrdering: checking wave consistency", {
    subtaskIds,
    allWaveIds,
    missing,
    extra,
    duplicates,
    optimisticInSubtasks: subtaskIds.filter(isOptimisticId),
    optimisticInWaves: allWaveIds.filter(isOptimisticId),
  });

  if (missing.length > 0) {
    errors.push({
      type: "wave_order",
      message: `Subtasks not assigned to any wave: ${missing.sort().join(", ")}`,
      subtaskIds: missing,
    });
  }
  if (extra.length > 0) {
    errors.push({
      type: "wave_order",
      message: `Unknown subtask IDs in waves: ${extra.sort().join(", ")}`,
      subtaskIds: extra,
    });
  }
  if (duplicates.length > 0) {
    const uniqueDuplicates = Array.from(new Set(duplicates));
    errors.push({
      type: "wave_order",
      message: `Subtasks assigned to multiple waves: ${uniqueDuplicates.sort().join(", ")}`,
      subtaskIds: uniqueDuplicates,
    });
  }

  // Check 2: Dependencies in earlier or same wave
  const idToWave = new Map<number, number>();
  waves.forEach((wave, waveIdx) => {
    wave.forEach((stId) => {
      idToWave.set(stId, waveIdx);
    });
  });

  for (const st of subtasks) {
    const stWave = idToWave.get(st.id);
    if (stWave === undefined) {
      continue; // Already caught by missing check
    }

    for (const depId of st.depends_on) {
      const depWave = idToWave.get(depId);
      if (depWave === undefined) {
        continue; // Invalid dep caught by dependency graph validation
      }

      if (depWave > stWave) {
        errors.push({
          type: "wave_order",
          message: `Subtask ${st.id} (wave ${stWave}) depends on subtask ${depId} (wave ${depWave}) which comes later. Dependencies must be in earlier waves.`,
          subtaskIds: [st.id, depId],
          waveIdx: stWave,
        });
      }
    }
  }

  // Check 3: File conflicts within same wave
  waves.forEach((wave, waveIdx) => {
    const waveSubtasks = subtasks.filter((st) => wave.includes(st.id));
    const filesUsed = new Map<string, number>();

    for (const st of waveSubtasks) {
      for (const file of st.files) {
        const existingStId = filesUsed.get(file);
        if (existingStId !== undefined) {
          errors.push({
            type: "file_conflict",
            message: `Wave ${waveIdx}: file '${file}' would be modified by both subtask ${existingStId} and subtask ${st.id}. This may cause conflicts in parallel execution.`,
            subtaskIds: [existingStId, st.id],
            waveIdx,
          });
        } else {
          filesUsed.set(file, st.id);
        }
      }
    }
  });

  return errors;
}

/**
 * Validate file paths for security.
 * Checks for path traversal, absolute paths, and empty paths.
 */
function validateFilePaths(files: string[]): ValidationError[] {
  const errors: ValidationError[] = [];

  for (const filePath of files) {
    // Check for empty paths
    if (!filePath || filePath.trim() === "") {
      errors.push({
        type: "path_security",
        message: "Empty file path is not allowed",
        subtaskIds: [],
      });
      continue;
    }

    // Check for path traversal
    if (filePath.includes("..")) {
      errors.push({
        type: "path_security",
        message: `File path contains directory traversal: ${filePath}`,
        subtaskIds: [],
      });
      continue;
    }

    // Check for absolute paths
    if (filePath.startsWith("/") || (filePath.length > 1 && filePath[1] === ":")) {
      errors.push({
        type: "path_security",
        message: `Absolute file paths are not allowed: ${filePath}. Use relative paths within workspace.`,
        subtaskIds: [],
      });
      continue;
    }
  }

  return errors;
}

/**
 * Client-side validation hook for subtasks and waves.
 * Ports backend validation logic to provide real-time feedback.
 */
export function useClientValidation(
  subtasks: SubTask[],
  waves: number[][]
): ValidationResult {
  return useMemo(() => {
    const errors: ValidationError[] = [];
    const warnings: ValidationError[] = [];

    // Validate dependency graph
    errors.push(...validateDependencyGraph(subtasks));

    // Validate wave ordering
    errors.push(...validateWaveOrdering(waves, subtasks));

    // Validate file paths
    const allFiles = subtasks.flatMap((st) => [...st.files, ...st.read_files]);
    errors.push(...validateFilePaths(allFiles));

    // Generate warnings for potential issues
    // Large waves (>5 parallel subtasks)
    const largeWaves = waves.filter((w) => w.length > 5);
    if (largeWaves.length > 0) {
      warnings.push({
        type: "wave_order",
        message: `${largeWaves.length} wave(s) have >5 parallel subtasks (may be slow)`,
        subtaskIds: [],
      });
    }

    // Too many waves (>10)
    if (waves.length > 10) {
      warnings.push({
        type: "wave_order",
        message: `${waves.length} waves is quite sequential (consider merging)`,
        subtaskIds: [],
      });
    }

    // Subtasks with many dependencies (>3)
    const complexDeps = subtasks.filter((st) => st.depends_on.length > 3);
    if (complexDeps.length > 0) {
      warnings.push({
        type: "missing_dep",
        message: `${complexDeps.length} subtask(s) have >3 dependencies (complex graph)`,
        subtaskIds: complexDeps.map((st) => st.id),
      });
    }

    return {
      isValid: errors.length === 0,
      errors,
      warnings,
    };
  }, [subtasks, waves]);
}
