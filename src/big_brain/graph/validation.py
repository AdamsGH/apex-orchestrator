"""Validation logic for subtasks and waves during review phase."""

from __future__ import annotations

import logging
from pathlib import Path
from big_brain.graph.state import SubTask

logger = logging.getLogger(__name__)


def validate_dependency_graph(subtasks: list[SubTask]) -> tuple[bool, list[str]]:
    """Validate subtask dependency graph for correctness.

    Checks for:
    1. Self-references (subtask depends on itself)
    2. Invalid dependency IDs (non-existent subtasks)
    3. Circular dependencies (A → B → C → A)

    Args:
        subtasks: List of SubTask TypedDicts to validate

    Returns:
        Tuple of (is_valid, errors) where errors is a list of validation messages

    Example:
        >>> subtasks = [
        ...     SubTask(id=1, depends_on=[2], ...),
        ...     SubTask(id=2, depends_on=[1], ...)
        ... ]
        >>> is_valid, errors = validate_dependency_graph(subtasks)
        >>> print(is_valid)
        False
        >>> print(errors)
        ['Circular dependency detected: subtask 1 → 2 → 1']
    """
    errors = []

    # Build adjacency list
    graph = {st["id"]: st["depends_on"] for st in subtasks}
    all_ids = set(graph.keys())

    # Check 1: Self-references
    for st_id, deps in graph.items():
        if st_id in deps:
            errors.append(f"Subtask {st_id} depends on itself")

    # Check 2: All dependency IDs exist
    for st_id, deps in graph.items():
        missing = [d for d in deps if d not in all_ids]
        if missing:
            errors.append(
                f"Subtask {st_id} has invalid dependencies: {missing} "
                "(these subtask IDs don't exist)"
            )

    # Check 3: Detect cycles using DFS
    visited = set()
    rec_stack = set()
    cycle_path = []

    def has_cycle(node: int, path: list[int]) -> bool:
        """DFS to detect cycles, tracking path for error messages."""
        visited.add(node)
        rec_stack.add(node)
        path.append(node)

        for dep in graph.get(node, []):
            if dep not in visited:
                if has_cycle(dep, path):
                    return True
            elif dep in rec_stack:
                # Found cycle - build error message with path
                cycle_start_idx = path.index(dep)
                cycle = path[cycle_start_idx:] + [dep]
                cycle_str = " → ".join(map(str, cycle))
                errors.append(f"Circular dependency detected: {cycle_str}")
                return True

        rec_stack.remove(node)
        path.pop()
        return False

    for st_id in graph:
        if st_id not in visited:
            has_cycle(st_id, [])

    is_valid = len(errors) == 0
    return is_valid, errors


def validate_wave_ordering(
    waves: list[list[int]],
    subtasks: list[SubTask]
) -> tuple[bool, list[str]]:
    """Validate wave ordering and structure.

    Checks for:
    1. All subtask IDs present exactly once across all waves
    2. Dependencies appear in earlier waves than dependents
    3. No file conflicts within same wave (same file modified by multiple subtasks)

    Args:
        waves: List of waves, each wave is a list of subtask IDs
        subtasks: List of SubTask TypedDicts

    Returns:
        Tuple of (is_valid, errors) where errors is a list of validation messages

    Example:
        >>> waves = [[1, 2], [3]]
        >>> subtasks = [
        ...     SubTask(id=1, files=["a.py"], depends_on=[], ...),
        ...     SubTask(id=2, files=["a.py"], depends_on=[], ...)
        ... ]
        >>> is_valid, errors = validate_wave_ordering(waves, subtasks)
        >>> print(errors)
        ['Wave 0: file "a.py" modified by both subtask 1 and subtask 2']
    """
    errors = []

    # Check 1: All IDs present exactly once
    all_wave_ids = [st_id for wave in waves for st_id in wave]
    subtask_ids = [st["id"] for st in subtasks]

    missing = set(subtask_ids) - set(all_wave_ids)
    extra = set(all_wave_ids) - set(subtask_ids)
    duplicates = [st_id for st_id in all_wave_ids if all_wave_ids.count(st_id) > 1]

    if missing:
        errors.append(f"Subtasks not assigned to any wave: {sorted(missing)}")
    if extra:
        errors.append(f"Unknown subtask IDs in waves: {sorted(extra)}")
    if duplicates:
        errors.append(f"Subtasks assigned to multiple waves: {sorted(set(duplicates))}")

    # Check 2: Dependencies in earlier or same wave
    id_to_wave = {}
    for wave_idx, wave in enumerate(waves):
        for st_id in wave:
            id_to_wave[st_id] = wave_idx

    for st in subtasks:
        st_wave = id_to_wave.get(st["id"])
        if st_wave is None:
            continue  # Already caught by missing check

        for dep_id in st["depends_on"]:
            dep_wave = id_to_wave.get(dep_id)
            if dep_wave is None:
                continue  # Invalid dep caught by dependency graph validation

            if dep_wave > st_wave:
                errors.append(
                    f"Subtask {st['id']} (wave {st_wave}) depends on "
                    f"subtask {dep_id} (wave {dep_wave}) which comes later. "
                    f"Dependencies must be in earlier waves."
                )

    # Check 3: File conflicts within same wave
    for wave_idx, wave in enumerate(waves):
        wave_subtasks = [st for st in subtasks if st["id"] in wave]
        files_used = {}

        for st in wave_subtasks:
            for file in st["files"]:
                if file in files_used:
                    errors.append(
                        f"Wave {wave_idx}: file '{file}' would be modified by both "
                        f"subtask {files_used[file]} and subtask {st['id']}. "
                        f"This may cause conflicts in parallel execution."
                    )
                else:
                    files_used[file] = st["id"]

    is_valid = len(errors) == 0
    return is_valid, errors


def validate_file_paths(files: list[str], workspace: Path) -> tuple[bool, list[str]]:
    """Validate file paths for security.

    Checks for:
    1. No path traversal attempts (../)
    2. Paths are relative (not absolute)
    3. Paths are within workspace (security check)

    Args:
        files: List of file paths to validate
        workspace: Base workspace path

    Returns:
        Tuple of (is_valid, errors) where errors is a list of validation messages

    Example:
        >>> validate_file_paths(["../etc/passwd"], Path("/workspace"))
        (False, ['File path contains directory traversal: ../etc/passwd'])
    """
    errors = []

    for file_path in files:
        # Check for empty paths
        if not file_path or file_path.strip() == "":
            errors.append("Empty file path is not allowed")
            continue

        # Check for path traversal
        if ".." in file_path:
            errors.append(f"File path contains directory traversal: {file_path}")
            continue

        # Check for absolute paths
        if file_path.startswith("/") or (len(file_path) > 1 and file_path[1] == ":"):
            errors.append(
                f"Absolute file paths are not allowed: {file_path}. "
                f"Use relative paths within workspace."
            )
            continue

        # Validate path is within workspace (resolve and check)
        try:
            full_path = (workspace / file_path).resolve()
            if not str(full_path).startswith(str(workspace.resolve())):
                errors.append(
                    f"File path escapes workspace: {file_path}"
                )
        except (ValueError, OSError) as e:
            errors.append(f"Invalid file path '{file_path}': {e}")

    is_valid = len(errors) == 0
    return is_valid, errors
