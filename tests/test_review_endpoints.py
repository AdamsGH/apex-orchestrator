"""Tests for review/edit API endpoints."""

import pytest
from big_brain.graph.state import TaskStatus, SubTaskStatus, SubTask
from big_brain.graph.validation import (
    validate_dependency_graph,
    validate_wave_ordering,
    validate_file_paths,
)
from pathlib import Path


def test_validation_dependency_graph_valid():
    """Test dependency graph validation with valid graph."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": [],
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
        {
            "id": 2,
            "description": "Task 2",
            "files": [],
            "read_files": [],
            "depends_on": [1],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
    ]

    is_valid, errors = validate_dependency_graph(subtasks)
    assert is_valid
    assert len(errors) == 0


def test_validation_dependency_graph_circular():
    """Test dependency graph validation with circular dependency."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": [],
            "read_files": [],
            "depends_on": [2],  # 1 → 2
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
        {
            "id": 2,
            "description": "Task 2",
            "files": [],
            "read_files": [],
            "depends_on": [1],  # 2 → 1 (circular!)
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
    ]

    is_valid, errors = validate_dependency_graph(subtasks)
    assert not is_valid
    assert any("circular" in err.lower() for err in errors)


def test_validation_dependency_graph_self_reference():
    """Test dependency graph validation with self-reference."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": [],
            "read_files": [],
            "depends_on": [1],  # Self-reference
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        }
    ]

    is_valid, errors = validate_dependency_graph(subtasks)
    assert not is_valid
    assert any("itself" in err for err in errors)


def test_validation_dependency_graph_invalid_id():
    """Test dependency graph validation with invalid dependency ID."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": [],
            "read_files": [],
            "depends_on": [999],  # Non-existent ID
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        }
    ]

    is_valid, errors = validate_dependency_graph(subtasks)
    assert not is_valid
    assert any("invalid dependencies" in err.lower() for err in errors)


def test_validation_wave_ordering_valid():
    """Test wave ordering validation with valid ordering."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": ["a.py"],
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
        {
            "id": 2,
            "description": "Task 2",
            "files": ["b.py"],
            "read_files": [],
            "depends_on": [1],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
    ]

    waves = [[1], [2]]
    is_valid, errors = validate_wave_ordering(waves, subtasks)
    assert is_valid
    assert len(errors) == 0


def test_validation_wave_ordering_invalid_dependency():
    """Test wave ordering validation with dependency in later wave."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": [],
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
        {
            "id": 2,
            "description": "Task 2",
            "files": [],
            "read_files": [],
            "depends_on": [1],  # Depends on 1
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
    ]

    waves = [[2], [1]]  # Invalid: 2 depends on 1, but 2 comes first
    is_valid, errors = validate_wave_ordering(waves, subtasks)
    assert not is_valid
    assert any("depends on" in err for err in errors)


def test_validation_wave_ordering_file_conflict():
    """Test wave ordering validation with file conflict in same wave."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": ["a.py"],
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
        {
            "id": 2,
            "description": "Task 2",
            "files": ["a.py"],  # Same file as task 1
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
    ]

    waves = [[1, 2]]  # Both in same wave - file conflict
    is_valid, errors = validate_wave_ordering(waves, subtasks)
    assert not is_valid
    assert any("file" in err.lower() and "a.py" in err for err in errors)


def test_validation_wave_ordering_missing_subtask():
    """Test wave ordering validation with missing subtask."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": [],
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
        {
            "id": 2,
            "description": "Task 2",
            "files": [],
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        },
    ]

    waves = [[1]]  # Subtask 2 is missing
    is_valid, errors = validate_wave_ordering(waves, subtasks)
    assert not is_valid
    assert any("not assigned" in err.lower() or "not in any wave" in err.lower() for err in errors)


def test_validation_wave_ordering_duplicate_subtask():
    """Test wave ordering validation with duplicate subtask."""
    subtasks: list[SubTask] = [
        {
            "id": 1,
            "description": "Task 1",
            "files": [],
            "read_files": [],
            "depends_on": [],
            "model": "haiku",
            "status": SubTaskStatus.PENDING,
            "result": None,
            "validation_feedback": None,
        }
    ]

    waves = [[1], [1]]  # Subtask 1 appears twice
    is_valid, errors = validate_wave_ordering(waves, subtasks)
    assert not is_valid
    assert any("multiple waves" in err.lower() or "duplicate" in err.lower() for err in errors)


def test_validation_file_paths_valid():
    """Test file path validation with valid paths."""
    workspace = Path("/workspace")
    files = ["src/main.py", "README.md", "frontend/App.tsx"]

    is_valid, errors = validate_file_paths(files, workspace)
    assert is_valid
    assert len(errors) == 0


def test_validation_file_paths_traversal():
    """Test file path validation with path traversal."""
    workspace = Path("/workspace")
    files = ["../etc/passwd"]

    is_valid, errors = validate_file_paths(files, workspace)
    assert not is_valid
    assert any("traversal" in err for err in errors)


def test_validation_file_paths_absolute():
    """Test file path validation with absolute path."""
    workspace = Path("/workspace")
    files = ["/etc/passwd"]

    is_valid, errors = validate_file_paths(files, workspace)
    assert not is_valid
    assert any("absolute" in err.lower() for err in errors)


def test_validation_file_paths_empty():
    """Test file path validation with empty path."""
    workspace = Path("/workspace")
    files = [""]

    is_valid, errors = validate_file_paths(files, workspace)
    assert not is_valid
    assert any("empty" in err.lower() for err in errors)


# Note: Integration tests with actual FastAPI client would require:
# - Mock graph setup
# - Test fixtures for tasks in different states
# - Async client configuration
#
# These tests focus on validation logic which is the core of review endpoints.
# Full E2E tests should be added once the graph can be mocked properly.
