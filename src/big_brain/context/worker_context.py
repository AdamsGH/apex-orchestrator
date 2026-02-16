"""Worker context builder - creates optimized context packets for subtasks.

Pre-loads file contents and filters RAG/MCP results by file paths so workers
can go straight to editing without calling file_editor_read.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from big_brain.config import config
from big_brain.graph.state import ContextData, SubTask

logger = logging.getLogger(__name__)

# Token budget allocation (must sum to 1.0)
_BUDGET_PATTERNS = 0.15
_BUDGET_DEFINITIONS = 0.15
_BUDGET_EXAMPLES = 0.20
_BUDGET_FILES = 0.50

# Max file size to pre-read (chars)
_MAX_FILE_SIZE = 5000


def build_worker_context(
    subtask: SubTask,
    full_context: ContextData,
    max_tokens: int | None = None,
    workspace: str | None = None,
) -> dict[str, str]:
    """Build optimized context for a single worker.

    Priority order:
    1. Pre-read target files (50% budget) — avoids worker read calls
    2. RAG examples for related files (20% budget)
    3. MCP definitions matching subtask files (15% budget)
    4. Project patterns from skills/ (15% budget)

    Args:
        subtask: SubTask with description, files, etc.
        full_context: Full context from analyze phase
        max_tokens: Max tokens (defaults to config.context_optimization.worker_max_tokens)
        workspace: Workspace path for file pre-reading (defaults to config.workspace_root)

    Returns:
        Dict with four sections: patterns, definitions, examples, file_contents
    """
    max_tokens = max_tokens or config.context_optimization.worker_max_tokens
    workspace = workspace or config.workspace_root

    # 1. Pre-read target files (highest priority — eliminates read round trips)
    file_contents = _pre_read_files(subtask, workspace)

    # 2. Filter RAG examples by subtask files and directories
    examples = _filter_examples(subtask, full_context)

    # 3. Extract MCP definitions matching subtask file paths
    definitions = _extract_definitions(subtask, full_context)

    # 4. Filter project patterns by file type
    patterns = _filter_patterns(subtask, full_context)

    # Budget tokens across sections
    file_contents = _truncate(file_contents, max_tokens * _BUDGET_FILES)
    examples = _truncate(examples, max_tokens * _BUDGET_EXAMPLES)
    definitions = _truncate(definitions, max_tokens * _BUDGET_DEFINITIONS)
    patterns = _truncate(patterns, max_tokens * _BUDGET_PATTERNS)

    total_chars = len(patterns) + len(definitions) + len(examples) + len(file_contents)
    logger.info(
        "Worker context for subtask %d: %d chars total "
        "(files=%d, examples=%d, definitions=%d, patterns=%d)",
        subtask["id"], total_chars,
        len(file_contents), len(examples), len(definitions), len(patterns),
    )

    return {
        "patterns": patterns,
        "definitions": definitions,
        "examples": examples,
        "file_contents": file_contents,
    }


def _pre_read_files(subtask: SubTask, workspace: str) -> str:
    """Pre-read target files from workspace.

    For each file in subtask.files:
    - If exists and < _MAX_FILE_SIZE chars → include full content
    - If exists but too large → include first _MAX_FILE_SIZE chars with truncation note
    - If doesn't exist → mark as "(new file — does not exist yet)"

    This eliminates the need for workers to call file_editor_read.
    """
    sections = []
    workspace_path = Path(workspace)

    for filepath in subtask.get("files", []):
        full_path = (workspace_path / filepath.lstrip("/")).resolve()

        # Security: ensure path is within workspace
        if not str(full_path).startswith(str(workspace_path.resolve())):
            continue

        if full_path.exists() and full_path.is_file():
            try:
                content = full_path.read_text()
                if len(content) > _MAX_FILE_SIZE:
                    content = content[:_MAX_FILE_SIZE] + "\n\n... (truncated)"
                sections.append(f"### {filepath}\n```\n{content}\n```")
            except Exception as e:
                logger.warning("Failed to pre-read %s: %s", filepath, e)
                sections.append(f"### {filepath}\n(read error: {e})")
        else:
            sections.append(f"### {filepath}\n(new file — does not exist yet)")

    # Also pre-read read_files if small enough
    for filepath in subtask.get("read_files", [])[:5]:  # Limit to 5 read_files
        full_path = (workspace_path / filepath.lstrip("/")).resolve()

        if not str(full_path).startswith(str(workspace_path.resolve())):
            continue

        if full_path.exists() and full_path.is_file():
            try:
                content = full_path.read_text()
                if len(content) > _MAX_FILE_SIZE:
                    content = content[:_MAX_FILE_SIZE] + "\n\n... (truncated)"
                sections.append(f"### {filepath} (read-only context)\n```\n{content}\n```")
            except Exception as e:
                logger.warning("Failed to pre-read %s: %s", filepath, e)

    return "\n\n".join(sections)


def _extract_definitions(subtask: SubTask, context: ContextData) -> str:
    """Extract MCP definitions matching subtask file paths.

    Matches by file path (not description text) — much more reliable.
    """
    definitions = []
    mcp_results = context.get("mcp_results", {})
    if not mcp_results:
        return ""

    subtask_files = set(subtask.get("files", []) + subtask.get("read_files", []))
    subtask_dirs = {str(Path(f).parent) for f in subtask_files}

    # DB models — match by file path
    for model in mcp_results.get("db_models", []):
        model_file = model.get("file", "")
        if model_file in subtask_files or str(Path(model_file).parent) in subtask_dirs:
            definitions.append(f"# DB Model: {model['name']}\n{model.get('definition', '')}")

    # Pydantic schemas — match by file path
    for schema in mcp_results.get("pydantic_schemas", []):
        schema_file = schema.get("file", "")
        if schema_file in subtask_files or str(Path(schema_file).parent) in subtask_dirs:
            definitions.append(f"# Schema: {schema['name']}\n{schema.get('definition', '')}")

    # API endpoints — match by path in description
    description_lower = subtask["description"].lower()
    for endpoint in mcp_results.get("api_endpoints", []):
        if endpoint.get("path", "").lower() in description_lower:
            definitions.append(f"# Endpoint: {endpoint['path']}\n{endpoint.get('code', '')}")

    # TypeScript types — match by file path
    for ts_type in mcp_results.get("ts_types", []):
        type_name = ts_type.get("name", "").lower()
        if type_name in description_lower:
            definitions.append(f"# Type: {ts_type['name']}\n{ts_type.get('definition', '')}")

    return "\n\n".join(definitions)


def _filter_examples(subtask: SubTask, context: ContextData) -> str:
    """Filter RAG results by subtask files AND directories.

    Matches:
    1. Exact file path match
    2. Same directory match (if subtask touches src/api/routers/foo.py,
       include RAG results from src/api/routers/)
    """
    examples = []
    relevant_code = context.get("relevant_code", {})
    if not relevant_code:
        return ""

    subtask_files = set(subtask.get("files", []) + subtask.get("read_files", []))
    subtask_dirs = {str(Path(f).parent) for f in subtask_files}

    for file_path, content in relevant_code.items():
        # Exact match
        if file_path in subtask_files:
            examples.append(f"# {file_path}\n{content}")
            continue

        # Directory match
        if str(Path(file_path).parent) in subtask_dirs:
            examples.append(f"# {file_path} (related)\n{content}")

    return "\n\n".join(examples)


def _filter_patterns(subtask: SubTask, context: ContextData) -> str:
    """Extract relevant project patterns based on subtask file extensions."""
    patterns = []
    project_patterns = context.get("project_patterns", {})
    if not project_patterns:
        return ""

    has_py = any(f.endswith(".py") for f in subtask.get("files", []))
    has_ts = any(f.endswith((".ts", ".tsx")) for f in subtask.get("files", []))
    has_md = any(f.endswith(".md") for f in subtask.get("files", []))

    if has_py and "backend" in project_patterns:
        patterns.append(project_patterns["backend"])
    if has_ts and "frontend" in project_patterns:
        patterns.append(project_patterns["frontend"])
    # Markdown files don't need patterns

    return "\n\n".join(patterns)


def _truncate(text: str, max_tokens: float) -> str:
    """Truncate text to approximate token limit (4 chars ≈ 1 token)."""
    if not text:
        return ""
    max_chars = int(max_tokens * 4)
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n... (truncated)"
