"""APEX OpenHands Worker — execute subtasks via OpenHands SDK."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from big_brain.config import config
from big_brain.graph.state import SubTask, WorkerResult
from big_brain.workers.routing import get_model_for_subtask, litellm_model

logger = logging.getLogger(__name__)


async def run_worker(
    subtask: SubTask,
    workspace_path: str | None = None,
) -> WorkerResult:
    """Execute a subtask using OpenHands SDK.

    Creates an OpenHands Conversation with FileEditor and Terminal tools,
    sends the task description, and collects results including cost metrics.

    Args:
        subtask: SubTask definition with description, files, model, etc.
        workspace_path: Override workspace (e.g. git worktree path).
            Defaults to config.workspace_root.

    Returns:
        WorkerResult with success, changed_files, cost, tokens_used, duration.
    """
    from openhands.sdk import LLM, Agent, Conversation, Tool
    from openhands.tools.file_editor import FileEditorTool
    from openhands.tools.terminal import TerminalTool

    subtask_id = subtask["id"]
    description = subtask["description"]
    files = subtask.get("files", [])
    read_files = subtask.get("read_files", [])
    workspace = workspace_path or config.workspace_root

    logger.info("Worker starting subtask %d: %s", subtask_id, description[:60])

    # Select model via routing
    model_id = get_model_for_subtask(subtask)
    logger.debug("Subtask %d using model: %s", subtask_id, model_id)

    start_time = time.time()

    try:
        # Initialize LLM with openrouter/ prefix for LiteLLM
        # Limit max_tokens to avoid exceeding context window (200k total)
        llm = LLM(
            model=litellm_model(model_id),
            api_key=config.models.api_key,
            base_url=config.models.base_url,
            max_tokens=8000,  # Reasonable output limit
        )

        # Create agent with FileEditor and Terminal tools
        agent = Agent(
            llm=llm,
            tools=[
                Tool(name=FileEditorTool.name),
                Tool(name=TerminalTool.name),
            ],
        )

        # Build task prompt
        task_prompt = _build_task_prompt(description, files, read_files)

        # Create conversation and run
        # Reduce max_iteration from 30 to 10 to stay within context limits
        conversation = Conversation(
            agent=agent,
            workspace=workspace,
            max_iteration_per_run=10,
        )

        # Run in executor to avoid blocking the event loop
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: _run_conversation(conversation, task_prompt),
        )

        duration = time.time() - start_time

        # Extract metrics from LLM
        tokens_used = 0
        cost = 0.0
        if hasattr(llm, "metrics"):
            metrics = llm.metrics
            tokens_used = getattr(metrics, "total_tokens", 0)
            cost = getattr(metrics, "total_cost", 0.0)

        # Get changed files from workspace
        changed_files = await _detect_changed_files(workspace)

        logger.info(
            "Subtask %d completed in %.1fs (tokens=%d, cost=$%.4f, files=%d)",
            subtask_id, duration, tokens_used, cost, len(changed_files),
        )

        return WorkerResult(
            subtask_id=subtask_id,
            success=True,
            changed_files=changed_files,
            error=None,
            tokens_used=tokens_used,
            cost=cost,
            duration=duration,
        )

    except Exception as e:
        duration = time.time() - start_time
        error_msg = f"OpenHands execution failed: {e}"
        logger.error("Subtask %d failed after %.1fs: %s", subtask_id, duration, e, exc_info=True)

        return WorkerResult(
            subtask_id=subtask_id,
            success=False,
            changed_files=[],
            error=error_msg,
            tokens_used=0,
            cost=0.0,
            duration=duration,
        )


def _build_task_prompt(
    description: str,
    files: list[str],
    read_files: list[str],
) -> str:
    """Build a prompt for the OpenHands agent.

    Args:
        description: Task description.
        files: Files to modify.
        read_files: Files to read for context.

    Returns:
        Formatted prompt string.
    """
    parts = [description]

    if files:
        parts.append(f"\nFiles to modify: {', '.join(files)}")

    if read_files:
        parts.append(f"\nRead these files for context first: {', '.join(read_files)}")

    return "\n".join(parts)


def _run_conversation(conversation: Any, prompt: str) -> None:
    """Run an OpenHands conversation synchronously (for use in executor)."""
    conversation.send_message(prompt)
    conversation.run()


async def _detect_changed_files(workspace: str) -> list[str]:
    """Detect files changed in the workspace via git."""
    proc = await asyncio.create_subprocess_exec(
        "git", "diff", "--name-only", "HEAD",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode != 0:
        return []
    return [f.strip() for f in stdout.decode().split("\n") if f.strip()]
