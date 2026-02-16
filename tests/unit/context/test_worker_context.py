"""Tests for worker context builder."""

from __future__ import annotations

import pytest

from big_brain.context.worker_context import build_worker_context
from big_brain.graph.state import ContextData, SubTask


@pytest.fixture
def full_context() -> ContextData:
    """Full context from analyze phase."""
    return {
        "relevant_code": {
            "src/api/routers/memes.py": "# Meme router example\nrouter = APIRouter()",
            "src/database/models.py": "# Tag model\nclass Tag(Base):\n    pass"
        },
        "mcp_results": {
            "db_models": [
                {
                    "name": "Tag",
                    "definition": "class Tag(Base):\n    id = Column(Integer)",
                    "file": "src/database/models.py",
                    "line": 10
                }
            ],
            "pydantic_schemas": [],
            "api_endpoints": [],
            "ts_types": []
        },
        "project_patterns": {
            "backend": "Use FastAPI routers\nUse SQLAlchemy ORM"
        },
        "db_models": [],
        "pydantic_schemas": [],
        "api_endpoints": [],
        "react_components": [],
        "raw_search_results": []
    }


@pytest.fixture
def backend_subtask() -> SubTask:
    """Backend subtask."""
    return {
        "id": 1,
        "description": "Add description field to Tag model",
        "files": ["src/database/models.py"],
        "read_files": [],
        "depends_on": [],
        "model": "haiku",
        "status": "pending"
    }


def test_filter_patterns_backend(backend_subtask: SubTask, full_context: ContextData):
    """Test pattern filtering for backend files."""
    context = build_worker_context(backend_subtask, full_context, max_tokens=2000)

    assert "patterns" in context
    assert "FastAPI" in context["patterns"]
    assert "SQLAlchemy" in context["patterns"]


def test_extract_definitions_for_tag(backend_subtask: SubTask, full_context: ContextData):
    """Test definition extraction when Tag is mentioned."""
    context = build_worker_context(backend_subtask, full_context, max_tokens=2000)

    assert "definitions" in context
    assert "Tag" in context["definitions"]
    assert "class Tag(Base)" in context["definitions"]


def test_filter_examples_by_files(backend_subtask: SubTask, full_context: ContextData):
    """Test examples filtered to subtask files."""
    context = build_worker_context(backend_subtask, full_context, max_tokens=2000)

    assert "examples" in context
    # Should include models.py but not routers
    assert "models.py" in context["examples"]
    assert "routers" not in context["examples"]


def test_truncation_applied(backend_subtask: SubTask, full_context: ContextData):
    """Test context truncated to max_tokens."""
    context = build_worker_context(backend_subtask, full_context, max_tokens=100)

    # With 100 token budget, total chars should be ~400
    total_chars = len(context["patterns"]) + len(context["definitions"]) + len(context["examples"])
    assert total_chars <= 500  # Some overhead allowed
