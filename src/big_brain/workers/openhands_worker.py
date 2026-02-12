"""APEX OpenHands Worker — execute subtasks via OpenHands SDK."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from big_brain.config import config
from big_brain.graph.state import SubTask, WorkerResult
from big_brain.workers.routing import get_model_for_subtask, litellm_model
from big_brain.utils.cost_tracking import track_llm_cost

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
    logger.info("  Files to modify: %s", files if files else "none")
    logger.info("  Files to read: %s", read_files if read_files else "none")

    # Select model via routing
    model_id = get_model_for_subtask(subtask)
    logger.info("  Using model: %s", model_id)

    start_time = time.time()

    try:
        # Initialize LLM with openrouter/ prefix for LiteLLM
        # Limit max_output_tokens to avoid exceeding context window (200k total)
        # Add timeout to prevent hanging on OpenRouter/provider issues
        llm = LLM(
            model=litellm_model(model_id),
            api_key=config.models.api_key,
            base_url=config.models.base_url,
            max_output_tokens=config.worker.max_output_tokens,
            timeout=config.worker.timeout,
        )

        # Create agent with FileEditor and Terminal tools
        agent = Agent(
            llm=llm,
            tools=[
                Tool(name=FileEditorTool.name),
                Tool(name=TerminalTool.name),
            ],
        )

        # Build task prompt with validation feedback if available
        validation_feedback = subtask.get("validation_feedback")
        task_prompt = _build_task_prompt(description, files, read_files, validation_feedback)

        # Log the prompt to verify it's concise
        logger.info("Subtask %d: Prompt length: %d chars", subtask_id, len(task_prompt))
        logger.info("Subtask %d: Prompt content:\n%s", subtask_id, task_prompt[:500])

        # Create conversation and run
        # Reduce max_iteration to 3 for efficiency (most simple tasks complete in 1-2 iterations)
        conversation = Conversation(
            agent=agent,
            workspace=workspace,
            max_iteration_per_run=config.worker.max_iteration,
        )

        # Run in executor to avoid blocking the event loop
        # Use cost tracker to capture LiteLLM metrics from OpenHands SDK
        logger.info(
            "Subtask %d: Starting OpenHands conversation (timeout: %ds)...",
            subtask_id,
            config.worker.timeout,
        )
        loop = asyncio.get_event_loop()

        # Track LLM costs during OpenHands conversation
        with track_llm_cost() as tracker:
            # Add timeout to prevent hanging forever
            try:
                await asyncio.wait_for(
                    loop.run_in_executor(
                        None,
                        lambda: _run_conversation(conversation, task_prompt),
                    ),
                    timeout=float(config.worker.timeout),
                )
            except asyncio.TimeoutError:
                duration = time.time() - start_time
                error_msg = f"OpenHands conversation timed out after {config.worker.timeout} seconds"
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
                )

            logger.info("Subtask %d: OpenHands conversation completed", subtask_id)
            duration = time.time() - start_time

            # Get metrics from tracker
            metrics = tracker.get_metrics()
            tokens_used = metrics["total_tokens"]
            prompt_tokens = metrics["prompt_tokens"]
            completion_tokens = metrics["completion_tokens"]
            cost = metrics["total_cost"]
            call_count = metrics["call_count"]

        # Get changed files from workspace
        changed_files = await _detect_changed_files(workspace)

        logger.info(
            "Subtask %d completed in %.1fs (tokens=%d [%d+%d], cost=$%.4f, calls=%d, files=%d)",
            subtask_id,
            duration,
            tokens_used,
            prompt_tokens,
            completion_tokens,
            cost,
            call_count,
            len(changed_files),
        )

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
            prompt_tokens=0,
            completion_tokens=0,
            cost=0.0,
            duration=duration,
            model=model_id if 'model_id' in locals() else "unknown",
            call_count=0,
        )


def _build_task_prompt(
    description: str,
    files: list[str],
    read_files: list[str],
    validation_feedback: list[str] | None = None,
) -> str:
    """Build a strict prompt for the OpenHands agent.

    Args:
        description: Task description.
        files: Files to modify.
        read_files: Files to read for context.
        validation_feedback: Errors from previous validation (for retry).

    Returns:
        Formatted prompt string with strict constraints.
    """
    parts = [description]

    # Add validation feedback if this is a retry
    if validation_feedback:
        parts.append("\n⚠️ PREVIOUS ATTEMPT FAILED - FIX THESE ISSUES:")
        for i, error in enumerate(validation_feedback, 1):
            parts.append(f"  {i}. {error}")
        parts.append("\nPlease fix the above issues in your implementation.")

    if read_files:
        parts.append(f"\nFirst, read these files for context: {', '.join(read_files)}")

    if files:
        parts.append(
            f"\nIMPORTANT: You MUST modify ONLY these files: {', '.join(files)}"
        )
        parts.append("Do NOT create or modify any other files.")
        parts.append("Do NOT modify configuration files, settings, or project metadata.")

    return "\n".join(parts)


def _run_conversation(conversation: Any, prompt: str) -> None:
    """Run an OpenHands conversation synchronously (for use in executor)."""
    conversation.send_message(prompt)
    conversation.run()


async def _detect_changed_files(workspace: str) -> list[str]:
    """Detect files changed in the workspace via git.

    Detects both modified tracked files and new untracked files.
    Filters out files in apex/ directory (orchestrator should not edit itself).
    """
    changed = set()

    # Get modified tracked files
    proc = await asyncio.create_subprocess_exec(
        "git", "diff", "--name-only", "HEAD",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode == 0:
        changed.update(f.strip() for f in stdout.decode().split("\n") if f.strip())

    # Get staged files
    proc = await asyncio.create_subprocess_exec(
        "git", "diff", "--cached", "--name-only",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode == 0:
        changed.update(f.strip() for f in stdout.decode().split("\n") if f.strip())

    # Get untracked files
    proc = await asyncio.create_subprocess_exec(
        "git", "ls-files", "--others", "--exclude-standard",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, _ = await proc.communicate()
    if proc.returncode == 0:
        changed.update(f.strip() for f in stdout.decode().split("\n") if f.strip())

    # Filter out apex/ and .claude/ directories
    # - apex/: orchestrator should not edit itself
    # - .claude/: OpenHands SDK creates settings.local.json in host workspace
    filtered = [
        f for f in changed
        if not f.startswith("apex/") and f != "apex"
        and not f.startswith(".claude/")
    ]

    return filtered
