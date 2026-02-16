"""APEX LangChain Agent Worker — execute subtasks via LangGraph react agent."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import tool

from big_brain.api.routes.cache import record_cache_event
from big_brain.config import config
from big_brain.graph.state import SubTask, WorkerResult
from big_brain.utils.llm import UsageTrackingCallback, create_llm, get_model_pricing
from big_brain.workers.routing import get_model_for_subtask

logger = logging.getLogger(__name__)


# ============================================================================
# Tool Factory (closure-based tools bound to workspace)
# ============================================================================


def _make_tools(workspace: str) -> list:
    """Create file editor tools bound to a specific workspace directory.

    Uses closures to capture workspace path, avoiding os.chdir() which is
    not async-safe and causes issues with parallel workers.

    Args:
        workspace: Absolute path to workspace/worktree directory

    Returns:
        List of LangChain @tool decorated functions
    """
    workspace_path = Path(workspace).resolve()

    @tool
    def file_editor_create(filepath: str, content: str) -> str:
        """Create a new file with content.

        Args:
            filepath: Path to create (relative to workspace root, e.g. 'src/main.py')
            content: File content to write

        Returns:
            Success message or error
        """
        try:
            clean_path = filepath.lstrip("/")
            path = (workspace_path / clean_path).resolve()

            if not str(path).startswith(str(workspace_path)):
                return f"ERROR: Path escapes workspace: {filepath}"

            logger.info(
                "[file_editor_create] Creating: %s → %s (workspace=%s)",
                filepath, path, workspace_path,
            )
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            logger.info("[file_editor_create] SUCCESS: Created %s (%d bytes)", path, len(content))
            return f"Successfully created file: {clean_path}"
        except Exception as e:
            error_msg = f"ERROR creating file {filepath}: {e}"
            logger.error("[file_editor_create] %s", error_msg)
            return error_msg

    @tool
    def file_editor_str_replace(filepath: str, old_str: str, new_str: str) -> str:
        """Replace text in existing file.

        Args:
            filepath: Path to file (relative to workspace root, e.g. 'src/main.py')
            old_str: Text to find (must be exact match, including whitespace)
            new_str: Text to replace with

        Returns:
            Success message or error with context
        """
        try:
            clean_path = filepath.lstrip("/")
            path = (workspace_path / clean_path).resolve()

            if not str(path).startswith(str(workspace_path)):
                return f"ERROR: Path escapes workspace: {filepath}"

            if not path.exists():
                return f"ERROR: File not found: {clean_path}"

            content = path.read_text()
            if old_str not in content:
                # Provide helpful context about what's in the file
                lines = content.split('\n')
                # Try to find similar lines for debugging
                search_first_line = old_str.split('\n')[0] if '\n' in old_str else old_str[:50]
                similar_lines = [
                    f"  Line {i+1}: {line[:100]}"
                    for i, line in enumerate(lines)
                    if search_first_line[:20] in line
                ][:3]

                hint = ""
                if similar_lines:
                    hint = f"\nSimilar lines found:\n" + "\n".join(similar_lines)

                return (
                    f"ERROR: Text not found in {clean_path}. "
                    f"Check whitespace (spaces/tabs/newlines) - they must match EXACTLY.{hint}"
                )

            new_content = content.replace(old_str, new_str, 1)
            path.write_text(new_content)
            logger.info("[file_editor_str_replace] SUCCESS: Modified %s", path)
            return f"Successfully modified file: {clean_path}"
        except Exception as e:
            return f"ERROR modifying file {filepath}: {e}"

    @tool
    def file_editor_read(filepath: str, max_chars: int = 8000) -> str:
        """Read file content (truncated to max_chars to save tokens).

        Args:
            filepath: Path to file (relative to workspace root, e.g. 'src/main.py')
            max_chars: Maximum characters to return (default 8000, ~2000 tokens)

        Returns:
            File content (possibly truncated) or error message
        """
        try:
            clean_path = filepath.lstrip("/")
            path = (workspace_path / clean_path).resolve()

            if not str(path).startswith(str(workspace_path)):
                return f"ERROR: Path escapes workspace: {filepath}"

            if not path.exists():
                return f"ERROR: File not found: {clean_path}. The file does not exist yet — you may need to create it first."

            content = path.read_text()

            # Truncate large files to save context tokens
            if len(content) > max_chars:
                truncated = content[:max_chars]
                lines_shown = truncated.count('\n')
                total_lines = content.count('\n')
                return (
                    f"File: {clean_path} (showing first {max_chars} chars / {lines_shown} of {total_lines} lines)\n\n"
                    f"{truncated}\n\n... (file truncated, {len(content) - max_chars} more characters)"
                )

            return f"File: {clean_path}\n\n{content}"
        except Exception as e:
            return f"ERROR reading file {filepath}: {e}"

    @tool
    def file_editor_insert_after(filepath: str, search: str, insert: str) -> str:
        """Insert text after a search pattern (more flexible than str_replace).

        Useful for adding imports, registering routers, etc. Finds the LAST
        occurrence of search pattern and inserts text after it.

        Args:
            filepath: Path to file (relative to workspace root, e.g. 'src/main.py')
            search: Pattern to search for (e.g., 'from src.api.routers import')
            insert: Text to insert after the pattern (will add newline before if needed)

        Returns:
            Success message or error
        """
        try:
            clean_path = filepath.lstrip("/")
            path = (workspace_path / clean_path).resolve()

            if not str(path).startswith(str(workspace_path)):
                return f"ERROR: Path escapes workspace: {filepath}"

            if not path.exists():
                return f"ERROR: File not found: {clean_path}"

            content = path.read_text()

            if search not in content:
                return f"ERROR: Pattern '{search[:50]}...' not found in {clean_path}"

            # Find last occurrence and insert after it
            parts = content.rsplit(search, 1)
            if len(parts) != 2:
                return f"ERROR: Unexpected split result for pattern in {clean_path}"

            # Smart newline handling: add newline before insert if search doesn't end with one
            separator = "" if search.endswith('\n') else "\n"
            new_content = parts[0] + search + separator + insert + parts[1]

            path.write_text(new_content)
            logger.info("[file_editor_insert_after] SUCCESS: Modified %s", path)
            return f"Successfully inserted text in {clean_path} after pattern '{search[:30]}...'"
        except Exception as e:
            return f"ERROR inserting in file {filepath}: {e}"

    @tool
    def file_editor_delete(filepath: str) -> str:
        """Delete a file.

        Args:
            filepath: Path to file (relative to workspace root, e.g. 'src/main.py')

        Returns:
            Success message or error
        """
        try:
            clean_path = filepath.lstrip("/")
            path = (workspace_path / clean_path).resolve()

            if not str(path).startswith(str(workspace_path)):
                return f"ERROR: Path escapes workspace: {filepath}"

            if not path.exists():
                return f"ERROR: File not found: {clean_path}"

            path.unlink()
            logger.info("[file_editor_delete] SUCCESS: Deleted %s", path)
            return f"Successfully deleted file: {clean_path}"
        except Exception as e:
            return f"ERROR deleting file {filepath}: {e}"

    return [
        file_editor_create,
        file_editor_str_replace,
        file_editor_insert_after,
        file_editor_read,
        file_editor_delete,
    ]


# ============================================================================
# Main Worker Function
# ============================================================================

# System prompt enforces tool usage and efficiency
_SYSTEM_PROMPT = (
    "You are a code editing agent. You MUST use the provided file editor tools "
    "to make ALL file changes. Never just describe changes — actually call the tools.\n\n"
    "Available tools:\n"
    "- file_editor_create(filepath, content) — create a new file\n"
    "- file_editor_str_replace(filepath, old_str, new_str) — replace text (exact match required)\n"
    "- file_editor_insert_after(filepath, search, insert) — insert text after pattern (more flexible)\n"
    "- file_editor_read(filepath, max_chars=8000) — read file (only if NOT pre-loaded below)\n"
    "- file_editor_delete(filepath) — delete a file\n\n"
    "IMPORTANT RULES:\n"
    "1. You MUST call at least one file editor tool. Text-only responses are FAILURES.\n"
    "2. Use RELATIVE paths (e.g., 'src/main.py'), never absolute paths.\n"
    "3. File contents are PRE-LOADED in your task prompt. Do NOT re-read files that are already shown.\n"
    "4. Only use file_editor_read for files NOT listed in FILE CONTENTS section.\n"
    "5. BE EFFICIENT: Call multiple tools in ONE turn when possible.\n"
    "6. Prefer insert_after over str_replace when adding imports/registrations.\n"
    "7. After making changes, respond with a brief summary of what you did."
)


async def run_worker(
    subtask: SubTask,
    workspace_path: str | None = None,
) -> WorkerResult:
    """Execute a single subtask via LangGraph react agent with tool calling.

    Creates a react agent with file editing tools, runs it with automatic
    tool calling loop, and monitors execution.

    Args:
        subtask: Subtask definition with description, files to modify, etc.
        workspace_path: Optional worktree path override (if None, uses config.workspace_root)

    Returns:
        WorkerResult with success status, changed files, tokens used, cost, etc.
    """
    subtask_id = subtask["id"]
    description = subtask["description"]
    files = subtask["files"]
    read_files = subtask.get("read_files", [])
    validation_feedback = subtask.get("validation_feedback")
    worker_context = subtask.get("worker_context")

    start_time = time.time()
    workspace = workspace_path or config.workspace_root

    logger.info("Subtask %d: Starting react agent execution", subtask_id)
    logger.info("  Description: %s", description[:100])
    logger.info("  Files to modify: %s", files)
    logger.info("  Workspace: %s", workspace)

    try:
        # Prepare workspace
        Path(workspace).mkdir(parents=True, exist_ok=True)

        # Capture baseline state before worker execution
        baseline_state = await _capture_baseline_state(workspace)

        # Get model for this subtask
        model_id = get_model_for_subtask(subtask)
        logger.info("Subtask %d: Using model: %s", subtask_id, model_id)

        # Build task prompt
        task_prompt = _build_task_prompt(
            description=description,
            files=files,
            read_files=read_files,
            validation_feedback=validation_feedback,
            worker_context=worker_context,
        )

        # Create LLM via shared factory (routes through Bifrost/OpenRouter)
        llm = create_llm(model=model_id, temperature=0)

        # Create tools bound to workspace (closure-based, no os.chdir needed)
        tools = _make_tools(workspace)

        # Create agent (LangGraph 1.0+ API from langchain.agents)
        agent = create_agent(
            llm,
            tools=tools,
            system_prompt=_SYSTEM_PROMPT,
        )

        # Usage tracking callback
        usage_tracker = UsageTrackingCallback()

        # Run agent with timeout
        agent_timeout = min(float(config.worker.timeout), 120)
        logger.info("Subtask %d: Starting react agent (timeout: %ds)...", subtask_id, agent_timeout)

        try:
            result = await asyncio.wait_for(
                agent.ainvoke(
                    {"messages": [HumanMessage(content=task_prompt)]},
                    config={"callbacks": [usage_tracker], "recursion_limit": 15},
                ),
                timeout=agent_timeout,
            )

            # === DIAGNOSTIC LOGGING ===
            # Log all messages from the agent to understand exactly what happened
            messages = result.get("messages", [])
            tool_calls_made = 0
            tool_results = []

            for i, msg in enumerate(messages):
                msg_type = type(msg).__name__
                if isinstance(msg, AIMessage):
                    tc = getattr(msg, "tool_calls", [])
                    tool_calls_made += len(tc)
                    if tc:
                        for call in tc:
                            logger.info(
                                "Subtask %d msg[%d] AIMessage: tool_call=%s(%s)",
                                subtask_id, i, call.get("name", "?"),
                                str(call.get("args", {}))[:200],
                            )
                    else:
                        content_preview = (msg.content or "")[:200]
                        logger.info(
                            "Subtask %d msg[%d] AIMessage (text): %s",
                            subtask_id, i, content_preview,
                        )
                elif isinstance(msg, ToolMessage):
                    tool_results.append(msg.content)
                    logger.info(
                        "Subtask %d msg[%d] ToolMessage: %s",
                        subtask_id, i, (msg.content or "")[:200],
                    )
                elif isinstance(msg, HumanMessage):
                    logger.debug(
                        "Subtask %d msg[%d] HumanMessage: %s",
                        subtask_id, i, (msg.content or "")[:100],
                    )
                else:
                    logger.debug(
                        "Subtask %d msg[%d] %s: %s",
                        subtask_id, i, msg_type, str(msg.content)[:100],
                    )

            usage_metrics = usage_tracker.get_metrics()

            # Detect LiteLLM cache hit from agent messages
            worker_cache_hit = False
            for msg in messages:
                if isinstance(msg, AIMessage):
                    resp_meta = getattr(msg, "response_metadata", {}) or {}
                    hidden = resp_meta.get("_hidden_params", {}) or {}
                    if hidden.get("cache_hit"):
                        worker_cache_hit = True
                        break

            logger.info(
                "Subtask %d: Agent completed — tool_calls=%d, llm_calls=%d, "
                "tool_results=%d, total_messages=%d",
                subtask_id, tool_calls_made, usage_metrics["call_count"],
                len(tool_results), len(messages),
            )

            # Record cache event for tracking
            record_cache_event(
                hit=worker_cache_hit,
                phase=f"worker_{subtask_id}",
                model=model_id,
                tokens_saved=usage_metrics.get("total_tokens", 0) if worker_cache_hit else 0,
            )

        except asyncio.TimeoutError:
            duration = time.time() - start_time
            error_msg = f"React agent timed out after {agent_timeout} seconds"
            logger.error("Subtask %d: %s", subtask_id, error_msg)
            return WorkerResult(
                subtask_id=subtask_id,
                success=False,
                changed_files=[],
                error=error_msg,
                tokens_used=0,
                prompt_tokens=0,
                completion_tokens=0,
                cost=0.0,
                duration=duration,
                model=model_id,
                call_count=0,
                cache_hit=False,
            )

        # Extract metrics and calculate cost
        metrics = _extract_agent_metrics(model_id, subtask_id, usage_metrics)
        tokens_used = metrics["total_tokens"]
        prompt_tokens = metrics["prompt_tokens"]
        completion_tokens = metrics["completion_tokens"]
        cost = metrics["total_cost"]
        call_count = metrics["call_count"]

        # Detect changed files
        logger.info("Subtask %d: Detecting changed files with baseline comparison...", subtask_id)
        changed_files = await _detect_changed_files(workspace, baseline=baseline_state)

        logger.info("Subtask %d: File detection results:", subtask_id)
        logger.info("  - Changed files: %d", len(changed_files))
        if changed_files:
            logger.info("    Files: %s", changed_files[:10])

        # Check if agent modified expected files
        if not changed_files and files:
            # Additional diagnostic: check if files exist directly
            for expected_file in files:
                full_path = Path(workspace) / expected_file
                exists = full_path.exists()
                logger.warning(
                    "Subtask %d: Expected file %s exists=%s (full: %s)",
                    subtask_id, expected_file, exists, full_path,
                )
                if exists:
                    # File exists but wasn't detected — add it manually
                    logger.warning(
                        "Subtask %d: File %s exists but git didn't detect it! Adding manually.",
                        subtask_id, expected_file,
                    )
                    changed_files.append(expected_file)

        if not changed_files and files:
            error_msg = (
                f"Agent completed but did not modify any files. "
                f"Expected changes to: {', '.join(files)}. "
                f"Tool calls made: {tool_calls_made}. "
                f"Agent must use file editor tools to write files."
            )
            logger.error("Subtask %d: %s", subtask_id, error_msg)
            duration = time.time() - start_time
            return WorkerResult(
                subtask_id=subtask_id,
                success=False,
                changed_files=[],
                error=error_msg,
                tokens_used=tokens_used,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost=cost,
                duration=duration,
                model=model_id,
                call_count=call_count,
                cache_hit=False,
            )

        # Success!
        duration = time.time() - start_time
        logger.info("Subtask %d: SUCCESS (%.1fs, $%.4f)", subtask_id, duration, cost)

        return WorkerResult(
            subtask_id=subtask_id,
            success=True,
            changed_files=changed_files,
            error=None,
            tokens_used=tokens_used,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost=cost,
            duration=duration,
            model=model_id,
            call_count=call_count,
            cache_hit=worker_cache_hit,
        )

    except Exception as e:
        duration = time.time() - start_time
        error_msg = f"React agent error: {str(e)}"
        logger.error("Subtask %d: %s", subtask_id, error_msg)
        logger.exception("Subtask %d: Full traceback", subtask_id)

        return WorkerResult(
            subtask_id=subtask_id,
            success=False,
            changed_files=[],
            error=error_msg,
            tokens_used=0,
            prompt_tokens=0,
            completion_tokens=0,
            cost=0.0,
            duration=duration,
            model="unknown",
            call_count=0,
            cache_hit=False,
        )


def _build_task_prompt(
    description: str,
    files: list[str] | None = None,
    read_files: list[str] | None = None,
    validation_feedback: list[str] | None = None,
    worker_context: dict[str, str] | None = None,
) -> str:
    """Build task prompt for agent."""
    parts = [
        "TASK DESCRIPTION:",
        "",
        description,
    ]

    # Pre-loaded file contents (highest priority — eliminates read calls)
    if worker_context and worker_context.get("file_contents"):
        parts.append("\n" + "=" * 60)
        parts.append("FILE CONTENTS (pre-loaded — do NOT re-read these files)")
        parts.append("=" * 60)
        parts.append(worker_context["file_contents"])

    # MCP definitions
    if worker_context and worker_context.get("definitions"):
        parts.append("\n" + "=" * 60)
        parts.append("CODE DEFINITIONS")
        parts.append("=" * 60)
        parts.append(worker_context["definitions"])

    # Project patterns
    if worker_context and worker_context.get("patterns"):
        parts.append("\n" + "=" * 60)
        parts.append("PROJECT PATTERNS")
        parts.append("=" * 60)
        parts.append(worker_context["patterns"])

    # RAG examples (lowest priority in prompt — most likely truncated)
    if worker_context and worker_context.get("examples"):
        parts.append("\n" + "=" * 60)
        parts.append("CODE EXAMPLES")
        parts.append("=" * 60)
        parts.append(worker_context["examples"])

    if validation_feedback:
        parts.append("\n" + "!" * 60)
        parts.append("CRITICAL: PREVIOUS ATTEMPT FAILED")
        parts.append("!" * 60)
        parts.append("")
        parts.append("Your PREVIOUS attempt FAILED because you did not use file editor tools.")
        parts.append("You MUST call file_editor_create or file_editor_str_replace tools.")
        parts.append("DO NOT just describe the changes — you MUST call the tools.")
        parts.append("")
        for i, error in enumerate(validation_feedback, 1):
            parts.append(f"  {i}. {error}")

    if read_files:
        parts.append("\nFILES TO READ (for context):")
        for file_path in read_files[:10]:
            parts.append(f"  - {file_path}")

    if files:
        parts.append("\nFILES TO MODIFY (REQUIRED — use relative paths, e.g. 'src/main.py'):")
        for file_path in files:
            parts.append(f"  - {file_path}")

    parts.append(
        "\nREMINDER: You MUST call the file editor tools now. "
        "Do NOT respond with just text."
    )

    return "\n".join(parts)


def _extract_agent_metrics(model_id: str, subtask_id: int, usage_metrics: dict[str, Any] | None = None) -> dict[str, Any]:
    """Calculate cost based on token metrics from LLM.

    Args:
        model_id: Model identifier for pricing lookup
        subtask_id: Subtask ID for logging
        usage_metrics: Aggregated metrics from UsageTrackingCallback

    Returns:
        Dict with total_tokens, prompt_tokens, completion_tokens, total_cost, call_count
    """
    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0
    call_count = 0

    if usage_metrics:
        prompt_tokens = usage_metrics.get("prompt_tokens", 0)
        completion_tokens = usage_metrics.get("completion_tokens", 0)
        total_tokens = usage_metrics.get("total_tokens", 0)
        call_count = usage_metrics.get("call_count", 0)

        if total_tokens > 0:
            logger.info(
                "Subtask %d: LLM metrics (%d calls): "
                "%d prompt + %d completion = %d total tokens",
                subtask_id, call_count, prompt_tokens, completion_tokens, total_tokens
            )
        else:
            logger.warning("Subtask %d: No LLM metrics captured (total_tokens=0)", subtask_id)

    # Fallback estimate when no metrics available
    if total_tokens == 0:
        prompt_tokens = 100
        completion_tokens = 100
        total_tokens = 200
        call_count = max(call_count, 1)
        logger.debug("Subtask %d: Using fallback token estimate", subtask_id)

    # Calculate cost from shared pricing
    pricing = get_model_pricing(model_id)
    total_cost = (prompt_tokens * pricing["input"] / 1_000_000) + (
        completion_tokens * pricing["output"] / 1_000_000
    )

    logger.info("Subtask %d: Cost: $%.6f", subtask_id, total_cost)

    return {
        "total_tokens": total_tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_cost": total_cost,
        "call_count": call_count,
    }


async def _capture_baseline_state(workspace: str) -> dict[str, str]:
    """Capture baseline state (file hashes) of workspace."""
    baseline: dict[str, str] = {}

    logger.debug("Capturing baseline state in workspace: %s", workspace)

    proc = await asyncio.create_subprocess_exec(
        "git", "diff-index", "-z", "--cached", "HEAD",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        for entry in stdout.decode().split('\0'):
            if not entry.strip():
                continue
            parts = entry.split('\t')
            if len(parts) >= 2:
                metadata = parts[0].split()
                filepath = parts[1].strip()
                if len(metadata) >= 4:
                    baseline[filepath] = metadata[3]

    proc = await asyncio.create_subprocess_exec(
        "git", "diff-index", "-z", "HEAD",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        for entry in stdout.decode().split('\0'):
            if not entry.strip():
                continue
            parts = entry.split('\t')
            if len(parts) >= 2:
                metadata = parts[0].split()
                filepath = parts[1].strip()
                if len(metadata) >= 4 and filepath not in baseline:
                    baseline[filepath] = metadata[4] if len(metadata) > 4 else metadata[3]

    proc = await asyncio.create_subprocess_exec(
        "git", "ls-files", "--others", "--exclude-standard",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        untracked = [f.strip() for f in stdout.decode().split("\n") if f.strip()]
        for untracked_file in untracked:
            filepath = Path(workspace) / untracked_file
            if filepath.exists() and filepath.is_file():
                try:
                    content = filepath.read_bytes()
                    file_hash = hashlib.sha256(content).hexdigest()
                    baseline[untracked_file] = file_hash
                except Exception as e:
                    logger.warning("Failed to hash untracked file %s: %s", untracked_file, e)

    logger.info("Baseline state captured: %d files with hashes", len(baseline))
    return baseline


async def _detect_changed_files(workspace: str, baseline: dict[str, str] | None = None) -> list[str]:
    """Detect files changed in the workspace."""
    changed = set()

    logger.info("Detecting changed files in workspace: %s", workspace)

    # Use git status to detect tracked changes
    proc = await asyncio.create_subprocess_exec(
        "git", "status", "--porcelain",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()

    if proc.returncode == 0:
        for line in stdout.decode().split("\n"):
            if not line.strip() or len(line) < 3:
                continue

            status_code = line[:2]
            filepath = line[3:].strip()

            if "->" in filepath:
                filepath = filepath.split("->")[1].strip()

            if status_code.strip():  # Any non-empty status means the file changed
                changed.add(filepath)
    else:
        logger.warning("git status failed: rc=%d, stderr=%s", proc.returncode, stderr.decode())

    # ALSO check for untracked files explicitly
    proc_untracked = await asyncio.create_subprocess_exec(
        "git", "ls-files", "--others", "--exclude-standard",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout_untracked, stderr_untracked = await proc_untracked.communicate()

    untracked_files = []
    if proc_untracked.returncode == 0:
        untracked_files = [f.strip() for f in stdout_untracked.decode().split("\n") if f.strip()]
        if untracked_files:
            logger.info("Found %d untracked files: %s", len(untracked_files), untracked_files[:10])
        changed.update(untracked_files)
    else:
        logger.warning("git ls-files --others failed: rc=%d", proc_untracked.returncode)

    # Also check without --exclude-standard to catch gitignored files
    proc_all = await asyncio.create_subprocess_exec(
        "git", "ls-files", "--others",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout_all, _ = await proc_all.communicate()
    if proc_all.returncode == 0:
        all_untracked = [f.strip() for f in stdout_all.decode().split("\n") if f.strip()]
        if len(all_untracked) != len(untracked_files):
            excluded_files = set(all_untracked) - set(untracked_files)
            if excluded_files:
                logger.warning(
                    "Files filtered by gitignore (%d): %s",
                    len(excluded_files), list(excluded_files)[:10],
                )
                # Include gitignored files too — the worker created them intentionally
                changed.update(all_untracked)

    filtered = [f for f in changed if not (f.startswith("apex/") or f.startswith(".claude/"))]

    logger.info(
        "File filtering: detected=%d, blocked=%d, allowed=%d",
        len(changed), len(changed) - len(filtered), len(filtered),
    )

    if baseline is not None:
        worker_changes = []

        for filepath in filtered:
            if filepath not in baseline:
                worker_changes.append(filepath)
                logger.debug("New file (not in baseline): %s", filepath)
            else:
                full_path = Path(workspace) / filepath
                if not full_path.exists():
                    worker_changes.append(filepath)
                    logger.debug("Deleted file (was in baseline): %s", filepath)
                else:
                    try:
                        current_content = full_path.read_bytes()
                        current_hash = hashlib.sha256(current_content).hexdigest()
                        baseline_hash = baseline[filepath]

                        if current_hash != baseline_hash:
                            worker_changes.append(filepath)
                            logger.debug("Modified file (hash changed): %s", filepath)
                    except Exception as e:
                        logger.warning("Failed to hash file %s: %s", filepath, e)
                        worker_changes.append(filepath)

        logger.info(
            "Baseline comparison: dirty=%d, changed=%d",
            len(filtered), len(worker_changes),
        )

        return worker_changes

    return filtered
