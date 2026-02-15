"""APEX OpenHands Worker — execute subtasks via OpenHands SDK."""

from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path
from typing import Any

from big_brain.config import config
from big_brain.graph.state import SubTask, WorkerResult
from big_brain.workers.routing import get_model_for_subtask, litellm_model
from big_brain.utils.cost_tracking import track_llm_cost

logger = logging.getLogger(__name__)

# Track if tools are registered to avoid duplicate registration
_TOOLS_REGISTERED = False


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

    logger.debug("Preparing OpenHands tools for subtask %d", subtask_id)
    description = subtask["description"]
    files = subtask.get("files", [])
    read_files = subtask.get("read_files", [])
    workspace = workspace_path or config.workspace_root

    # CRITICAL: Block modifications to apex/ submodule
    # apex/ is the orchestrator's own code - workers should never modify it
    forbidden_files = [f for f in files if f.startswith("apex/")]
    if forbidden_files:
        error_msg = (
            f"Cannot modify files in apex/ submodule: {', '.join(forbidden_files)}. "
            f"The orchestrator should not modify its own source code. "
            f"Please create files in the main project workspace instead."
        )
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
            duration=0.0,
            model="",
            call_count=0,
        )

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
        tools_list = [
            Tool(name=FileEditorTool.name),
            Tool(name=TerminalTool.name),
        ]

        agent = Agent(
            llm=llm,
            tools=tools_list,
        )
        logger.debug("Agent created with tools: %s", [t.name for t in tools_list])

        # Build task prompt with validation feedback if available
        validation_feedback = subtask.get("validation_feedback")
        task_prompt = _build_task_prompt(description, files, read_files, validation_feedback)
        logger.debug("Task prompt: %d chars", len(task_prompt))

        # Create conversation and run
        # Increase max_iteration to allow proper tool execution
        # (agents need multiple iterations to call tools and process results)
        max_iter = max(config.worker.max_iteration, 15)

        # Debug logging for workspace path
        from pathlib import Path
        logger.info("Creating Conversation with workspace=%s (exists=%s)", workspace, Path(workspace).exists())

        conversation = Conversation(
            agent=agent,
            workspace=workspace,
            max_iteration_per_run=max_iter,
        )
        logger.debug("Conversation created (workspace=%s, max_iter=%d)", workspace, max_iter)

        # Capture baseline state BEFORE running the worker
        # This allows us to detect only files changed by the worker, not pre-existing dirty files
        logger.info("Subtask %d: Capturing baseline state before worker execution...", subtask_id)
        baseline_state = await _capture_baseline_state(workspace)

        # Run in executor to avoid blocking the event loop
        # Use cost tracker to capture LiteLLM metrics from OpenHands SDK
        logger.info(
            "Subtask %d: Starting OpenHands conversation (timeout: %ds)...",
            subtask_id,
            config.worker.timeout,
        )

        # Run OpenHands conversation
        # Note: OpenHands SDK doesn't use litellm callbacks directly, so we extract metrics manually
        # CRITICAL: Use shorter timeout (60s) for conversation execution because OpenHands SDK
        # can hang indefinitely on LLM API calls. Better to fail fast and retry than wait 10+ mins.
        conversation_timeout = min(float(config.worker.timeout), 60)  # Max 60 seconds
        try:
            conversation = await asyncio.wait_for(
                asyncio.to_thread(_run_conversation, conversation, task_prompt),
                timeout=conversation_timeout,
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

        # Extract metrics from OpenHands conversation object
        metrics = _extract_conversation_metrics(conversation, model_id, subtask_id)
        tokens_used = metrics["total_tokens"]
        prompt_tokens = metrics["prompt_tokens"]
        completion_tokens = metrics["completion_tokens"]
        cost = metrics["total_cost"]
        call_count = metrics["call_count"]

        # CRITICAL: Check if agent actually used any tools during execution
        # If files were expected but agent didn't use tools, this is a failure
        # that should trigger retry with stronger prompt
        tool_usage = _check_tool_usage(conversation, subtask_id)
        if not tool_usage["used_file_editor"] and files:
            error_msg = (
                f"Agent completed without using FileEditorTool. "
                f"Expected to modify: {', '.join(files)}. "
                f"The agent must actually CALL FileEditorTool to write files, "
                f"not just describe changes. "
                f"(Tool calls made: {tool_usage['tool_call_count']}, "
                f"Messages: {tool_usage['message_count']})"
            )
            logger.error("Subtask %d: %s", subtask_id, error_msg)
            logger.error("  Conversation had %d messages but no FileEditorTool calls", tool_usage['message_count'])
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
            )

        # Debug: Log baseline state before file detection
        logger.info("Subtask %d: Baseline state captured before worker: %d files", subtask_id, len(baseline_state))
        if baseline_state:
            logger.debug("  Baseline files: %s", list(baseline_state.keys())[:20])

        # Get changed files from git (workspace detection) with baseline diff
        # Pass baseline state to exclude pre-existing dirty files
        changed_files = await _detect_changed_files(workspace, baseline=baseline_state)

        # Log file detection results
        logger.info("Subtask %d: File detection results:", subtask_id)
        logger.info("  - Git detection: %d files", len(changed_files))
        if changed_files:
            logger.debug("    Git files: %s", changed_files[:10])

        # CRITICAL: If worker reports success but no files changed,
        # the agent likely described changes without using FileEditorTool.
        # Mark as FAILED so retry logic can re-attempt with stronger prompt.
        if not changed_files and files:
            # Log workspace state for debugging
            logger.error("Subtask %d: Agent did not modify expected files", subtask_id)
            logger.error("  Expected files: %s", files)
            logger.error("  Detected changes: %s", changed_files)
            logger.error("  Baseline state: %d files captured", len(baseline_state))

            try:
                git_status_result = await asyncio.create_subprocess_exec(
                    "git", "status", "--porcelain",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=workspace,
                )
                git_stdout, git_stderr = await git_status_result.communicate()
                git_status_output = git_stdout.decode() if git_status_result.returncode == 0 else f"ERROR: {git_stderr.decode()}"
                logger.error("  Git status output:\n%s", git_status_output)
            except Exception as e:
                logger.error("  Failed to get git status: %s", e)

            try:
                # Also check the actual files on disk
                for expected_file in files[:5]:  # Check first 5
                    expected_path = Path(workspace) / expected_file
                    exists = expected_path.exists()
                    logger.error("  File check: %s exists=%s", expected_file, exists)
            except Exception as e:
                logger.error("  Failed to check files: %s", e)

            error_msg = (
                f"Agent completed without modifying any files. "
                f"Expected changes to: {', '.join(files)}. "
                f"The agent must use FileEditorTool to actually write files."
            )
            logger.error("Subtask %d: %s", subtask_id, error_msg)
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
            )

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
    # CRITICAL: Put tool usage instructions FIRST so the model sees them immediately
    # Make them impossible to miss and follow with specific tool names
    parts = [
        "═" * 80,
        "🔧 CRITICAL TOOL USAGE REQUIREMENTS (YOU MUST FOLLOW THIS):",
        "═" * 80,
        "",
        "RULE #1: You MUST USE FileEditorTool for ALL file modifications",
        "         • create() method for new files",
        "         • str_replace() or edit() method for modifying existing files",
        "",
        "RULE #2: DESCRIPTION ALONE IS NOT ENOUGH",
        "         • Describing what you'll do is NOT the same as doing it",
        "         • Text explanations WITHOUT tool calls = FAILURE",
        "",
        "RULE #3: EVERY file change MUST use FileEditorTool",
        "         • No exceptions",
        "         • No partial execution",
        "         • All files must be modified with the tool",
        "",
        "RULE #4: If you can't modify a file with FileEditorTool, you've failed",
        "         • Find a different approach",
        "         • Use the tool, don't work around it",
        "",
        "════════════════════════════════════════════════════════════════════════════════",
        "TASK DESCRIPTION:",
        "════════════════════════════════════════════════════════════════════════════════",
        "",
        description,
    ]

    # Add validation feedback if this is a retry
    if validation_feedback:
        # Check if the error is about not using FileEditorTool
        has_no_files_error = any("without modifying" in str(err).lower() for err in validation_feedback)

        if has_no_files_error:
            parts.append("\n" + "!" * 80)
            parts.append("🚨 CRITICAL FAILURE FROM PREVIOUS ATTEMPT:")
            parts.append("!" * 80)
            parts.append("")
            parts.append("Your PREVIOUS attempt FAILED because you did NOT use FileEditorTool.")
            parts.append("")
            parts.append("You MUST:")
            parts.append("1. Actually CALL FileEditorTool.create() or FileEditorTool.str_replace()")
            parts.append("2. NOT just describe what changes you'd make")
            parts.append("3. Use the tool for EVERY file modification")
            parts.append("")
            parts.append("This is not optional. Without FileEditorTool calls, the task FAILS.")
            parts.append("")
            parts.append("ERRORS FROM PREVIOUS ATTEMPT:")
            parts.append("-" * 80)
        else:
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


def _run_conversation(conversation: Any, prompt: str) -> Any:
    """Run an OpenHands conversation synchronously.

    Args:
        conversation: OpenHands Conversation object
        prompt: Task prompt to send

    Returns:
        Conversation object after completion
    """
    logger.debug("Sending message to agent (%d chars)", len(prompt))
    logger.debug("Agent workspace: %s", conversation.workspace)

    # Log available tools in agent
    if hasattr(conversation, 'agent') and hasattr(conversation.agent, 'tools'):
        tools_available = [t.name if hasattr(t, 'name') else str(t) for t in conversation.agent.tools]
        logger.info("Agent tools available: %s", tools_available)

    conversation.send_message(prompt)

    logger.debug("Running conversation...")
    conversation.run()
    logger.info("Conversation completed")

    # Log conversation history to understand what agent did
    try:
        if hasattr(conversation, 'messages'):
            messages = conversation.messages
            logger.info("Conversation history (%d messages):", len(messages))
            for i, msg in enumerate(messages[-20:]):  # Last 20 messages
                if hasattr(msg, 'role'):
                    logger.info("  [%d] %s: %s", i, msg.role,
                               getattr(msg, 'content', str(msg))[:500])
        else:
            logger.debug("Conversation object has no messages attribute")

        # Log tool calls if available
        if hasattr(conversation, 'action_list'):
            logger.info("Tool calls made: %d", len(conversation.action_list))
            for i, action in enumerate(conversation.action_list[-10:]):  # Last 10 actions
                logger.info("  [%d] %s", i, action)
    except Exception as e:
        logger.warning("Failed to log conversation history: %s", e)

    return conversation


def _check_tool_usage(conversation: Any, subtask_id: int) -> dict[str, Any]:
    """Check if agent actually used FileEditorTool during execution.

    Analyzes conversation history to detect whether FileEditorTool was called.
    This prevents "agent completed without modifying files" errors caused by
    agents that describe changes but don't actually execute them.

    Args:
        conversation: OpenHands Conversation object after execution
        subtask_id: For logging

    Returns:
        Dict with keys:
        - used_file_editor: bool (True if FileEditorTool was called)
        - tool_call_count: int (total tool calls made)
        - message_count: int (total messages in conversation)
        - file_editor_calls: list (FileEditorTool call records)
    """
    result = {
        "used_file_editor": False,
        "tool_call_count": 0,
        "message_count": 0,
        "file_editor_calls": [],
    }

    try:
        # Check action_list for tool calls
        if hasattr(conversation, 'action_list') and conversation.action_list:
            result["tool_call_count"] = len(conversation.action_list)
            logger.info("Subtask %d: Checking tool usage - %d tool calls made", subtask_id, result["tool_call_count"])

            # Look for FileEditorTool calls
            for action in conversation.action_list:
                action_str = str(action)
                # Check various ways FileEditorTool might be represented
                if any(marker in action_str for marker in [
                    "FileEditorTool",
                    "file_editor",
                    "edit_tool",
                    "write_file",
                    "create_file"
                ]):
                    result["used_file_editor"] = True
                    result["file_editor_calls"].append(action_str)
                    logger.info("Subtask %d: Found FileEditorTool call: %s", subtask_id, action_str[:100])

        # Count messages
        if hasattr(conversation, 'messages'):
            result["message_count"] = len(conversation.messages)
            logger.info("Subtask %d: Conversation had %d messages", subtask_id, result["message_count"])

        # If no tool calls but files exist in action_list attribute, log details
        if result["tool_call_count"] == 0 and hasattr(conversation, 'action_list'):
            logger.warning("Subtask %d: No tool calls detected despite conversation running", subtask_id)
            if conversation.action_list:
                logger.warning("  Action list contents (first 5): %s",
                             str(conversation.action_list[:5])[:200])

    except Exception as e:
        logger.warning("Subtask %d: Failed to check tool usage: %s", subtask_id, e)
        # On error, assume agent didn't use tools (conservative approach)
        result["used_file_editor"] = False

    return result


def _get_model_pricing(model_id: str) -> dict[str, float]:
    """Get input/output pricing for a model in USD per 1M tokens.

    Args:
        model_id: Model identifier (e.g., "anthropic/claude-haiku-4.5")

    Returns:
        Dict with "input" and "output" pricing per 1M tokens
    """
    # Remove openrouter/ prefix if present
    model = model_id.replace("openrouter/", "").lower()

    # Pricing table for common models (OpenRouter rates, May 2025)
    # Format: model_pattern -> (input_price, output_price) per 1M tokens
    pricing_table = {
        # Claude models
        "claude-haiku": {"input": 0.80, "output": 4.0},  # Haiku 4.5
        "claude-opus": {"input": 15.0, "output": 75.0},  # Opus
        "claude-sonnet": {"input": 3.0, "output": 15.0},  # Sonnet 4, 4.5
        "claude-3-5": {"input": 3.0, "output": 15.0},    # Claude 3.5 Sonnet
        # Gemini models
        "gemini-2.5-pro": {"input": 2.0, "output": 10.0},
        "gemini-pro": {"input": 0.5, "output": 1.5},
        # DeepSeek models
        "deepseek": {"input": 0.14, "output": 0.28},
    }

    # Find matching pricing
    for pattern, prices in pricing_table.items():
        if pattern in model:
            logger.debug("Model pricing for '%s': input=%.2f, output=%.2f per 1M tokens", model, prices["input"], prices["output"])
            return prices

    # Default fallback: Claude Sonnet pricing
    logger.warning("Unknown model '%s', using Claude Sonnet pricing fallback", model_id)
    return {"input": 3.0, "output": 15.0}


def _extract_conversation_metrics(conversation: Any, model_id: str, subtask_id: int) -> dict[str, Any]:
    """Extract cost and usage metrics from OpenHands Conversation object.

    Uses the official OpenHands SDK conversation_stats API to extract metrics.

    Args:
        conversation: OpenHands Conversation object after run() completes
        model_id: Model identifier for fallback cost estimation
        subtask_id: Subtask ID for logging

    Returns:
        Dict with total_tokens, prompt_tokens, completion_tokens, total_cost, call_count
    """
    import litellm
    from openhands.sdk import ConversationStats

    logger.debug("Subtask %d: Extracting metrics from conversation object", subtask_id)

    # Primary strategy: Use official SDK API
    try:
        stats: ConversationStats = conversation.conversation_stats
        metrics = stats.get_combined_metrics()

        total_cost = metrics.accumulated_cost
        # Extract token usage from metrics
        prompt_tokens = sum(u.prompt_tokens for u in metrics.token_usages) if hasattr(metrics, 'token_usages') else 0
        completion_tokens = sum(u.completion_tokens for u in metrics.token_usages) if hasattr(metrics, 'token_usages') else 0
        total_tokens = prompt_tokens + completion_tokens
        call_count = len(metrics.response_latencies) if hasattr(metrics, 'response_latencies') else 1

        logger.info(
            "Subtask %d: Extracted metrics from conversation_stats: tokens=%d [%d+%d], cost=$%.4f, calls=%d",
            subtask_id, total_tokens, prompt_tokens, completion_tokens, total_cost, call_count
        )

        return {
            "total_tokens": total_tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_cost": total_cost,
            "call_count": max(call_count, 1),
        }
    except Exception as e:
        logger.warning(
            "Subtask %d: Failed to extract metrics from conversation_stats API: %s. Falling back to estimation.",
            subtask_id, e
        )

    # Fallback strategy: Estimate from conversation content
    total_tokens = 0
    prompt_tokens = 0
    completion_tokens = 0
    total_cost = 0.0
    call_count = 0

    # Check conversation history for messages
    if hasattr(conversation, "history"):
        history = getattr(conversation, "history", [])
        logger.debug("Subtask %d: Checking conversation history (%d messages)", subtask_id, len(history))

        estimated_chars = 0
        for msg in history:
            # Try to extract usage from individual messages
            if hasattr(msg, "usage"):
                usage = getattr(msg, "usage")
                if usage:
                    prompt_tokens += getattr(usage, "prompt_tokens", 0)
                    completion_tokens += getattr(usage, "completion_tokens", 0)
                    call_count += 1
            
            # Also count characters for estimation
            if hasattr(msg, "content"):
                content = getattr(msg, "content", "")
                if isinstance(content, str):
                    estimated_chars += len(content)

        total_tokens = prompt_tokens + completion_tokens
        
        # If no usage data, estimate from content
        if total_tokens == 0 and estimated_chars > 0:
            total_tokens = estimated_chars // 4  # ~4 chars per token
            prompt_tokens = int(total_tokens * 0.6)
            completion_tokens = int(total_tokens * 0.4)
            call_count = 1
            logger.info(
                "Subtask %d: Estimated metrics from content: tokens=%d [%d+%d] from %d chars",
                subtask_id, total_tokens, prompt_tokens, completion_tokens, estimated_chars
            )
        elif total_tokens > 0:
            logger.info(
                "Subtask %d: Extracted metrics from history: tokens=%d [%d+%d], calls=%d",
                subtask_id, total_tokens, prompt_tokens, completion_tokens, call_count
            )

    # Final fallback if still no data
    if total_tokens == 0:
        logger.warning(
            "Subtask %d: No metrics found in conversation object, using minimal fallback estimation",
            subtask_id
        )
        total_tokens = 500
        prompt_tokens = 300
        completion_tokens = 200
        call_count = 1

    # Calculate cost if not already available
    if total_cost == 0.0 and total_tokens > 0:
        try:
            # Use litellm to estimate cost based on model and token counts
            class MockUsage:
                def __init__(self, prompt_tokens: int, completion_tokens: int):
                    self.prompt_tokens = prompt_tokens
                    self.completion_tokens = completion_tokens
                    self.total_tokens = prompt_tokens + completion_tokens

            class MockResponse:
                def __init__(self, model: str, usage: MockUsage):
                    self.model = model
                    self.usage = usage

            model_for_cost = model_id.replace("openrouter/", "")
            mock_response = MockResponse(model_for_cost, MockUsage(prompt_tokens, completion_tokens))

            total_cost = litellm.completion_cost(completion_response=mock_response)
            logger.info("Subtask %d: Calculated cost using litellm: $%.4f", subtask_id, total_cost)
        except Exception as e:
            logger.warning("Subtask %d: Failed to calculate cost: %s", subtask_id, e)
            pricing = _get_model_pricing(model_id)
            total_cost = (prompt_tokens * pricing["input"] / 1_000_000) + (completion_tokens * pricing["output"] / 1_000_000)
            logger.info("Subtask %d: Using fallback cost estimate with %s pricing: $%.4f", subtask_id, model_id, total_cost)

    logger.info(
        "Subtask %d: Final metrics: tokens=%d [%d+%d], cost=$%.4f, calls=%d",
        subtask_id, total_tokens, prompt_tokens, completion_tokens, total_cost, call_count
    )

    return {
        "total_tokens": total_tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_cost": total_cost,
        "call_count": max(call_count, 1),
    }


async def _capture_baseline_state(workspace: str) -> dict[str, str]:
    """Capture baseline state (file hashes) of workspace before worker execution.

    This captures file hashes of all currently dirty/changed files so we can later
    determine which files were actually changed by the worker by comparing hashes.

    Args:
        workspace: Path to workspace directory.

    Returns:
        Dict mapping file paths to their git object hashes (hash = file content hash from git).
        For files not in git index, uses file content sha256 hash.
    """
    import hashlib
    baseline: dict[str, str] = {}

    logger.debug("Capturing baseline state in workspace: %s", workspace)

    # Get hash of all currently tracked files using git ls-files with hash-object
    # This shows us which files are different from HEAD
    proc = await asyncio.create_subprocess_exec(
        "git", "diff-index", "-z", "--cached", "HEAD",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        # Parse diff-index output for staged changes
        for entry in stdout.decode().split('\0'):
            if not entry.strip():
                continue
            # Format: ":oldmode newmode oldhash newhash status\tpath"
            parts = entry.split('\t')
            if len(parts) >= 2:
                metadata = parts[0].split()
                filepath = parts[1].strip()
                if len(metadata) >= 4:
                    # Use the new hash (after change)
                    file_hash = metadata[3]
                    baseline[filepath] = file_hash
    else:
        logger.warning("Baseline capture: git diff-index failed: %s", stderr.decode())

    # Also capture hashes of unstaged changes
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
                    # Use the working tree hash (what's currently on disk)
                    file_hash = metadata[4] if len(metadata) > 4 else metadata[3]
                    baseline[filepath] = file_hash
    else:
        logger.warning("Baseline capture: git diff-index (unstaged) failed: %s", stderr.decode())

    # Capture untracked files by computing their content hash directly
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
    else:
        logger.warning("Baseline capture: git ls-files failed: %s", stderr.decode())

    logger.info("Baseline state captured: %d files with hashes", len(baseline))
    if baseline:
        logger.debug("Baseline files (first 10): %s", list(baseline.keys())[:10])

    return baseline


async def _detect_changed_files(workspace: str, baseline: dict[str, str] | None = None) -> list[str]:
    """Detect files changed in the workspace via git, comparing against baseline hashes.

    Detects both modified tracked files and new untracked files.
    Filters out files in apex/ directory (orchestrator should not edit itself).

    When baseline is provided, compares file hashes to detect actual content changes:
    - Files modified from their baseline hash are returned
    - Files with same hash as baseline are excluded (pre-existing, not changed by worker)
    - New files not in baseline are returned (created by worker)

    Args:
        workspace: Path to workspace directory.
        baseline: Dict mapping file paths to their content hashes BEFORE worker execution.
            If None, returns all changed files (legacy behavior).

    Returns:
        List of changed file paths (files modified by worker, excluding pre-existing unchanged).
    """
    import hashlib

    changed = set()

    logger.info("Detecting changed files in workspace: %s", workspace)

    # Primary method: git status --porcelain (most reliable)
    # Format: XY filename or XY filename -> newname (for renames)
    # X = index status, Y = working tree status
    # Common codes: M (modified), A (added), D (deleted), R (renamed), ?? (untracked)
    proc = await asyncio.create_subprocess_exec(
        "git", "status", "--porcelain",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        for line in stdout.decode().split("\n"):
            if not line.strip():
                continue
            # Parse porcelain format: "XY filename" or "XY filename -> newname"
            # First two chars are status codes, rest is filename
            if len(line) >= 3:
                filename = line[3:].strip()
                # Handle renames: "R  old -> new" -> extract "new"
                if " -> " in filename:
                    filename = filename.split(" -> ")[1].strip()
                if filename:
                    changed.add(filename)
        logger.debug("git status --porcelain: found %d files", len(changed))
    else:
        logger.warning("git status --porcelain failed: %s", stderr.decode())

    # Fallback: Get modified tracked files
    proc = await asyncio.create_subprocess_exec(
        "git", "diff", "--name-only", "HEAD",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        tracked = [f.strip() for f in stdout.decode().split("\n") if f.strip()]
        logger.debug("git diff --name-only: found %d tracked files", len(tracked))
        changed.update(tracked)
    else:
        logger.warning("git diff --name-only failed: %s", stderr.decode())

    # Fallback: Get staged files
    proc = await asyncio.create_subprocess_exec(
        "git", "diff", "--cached", "--name-only",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        staged = [f.strip() for f in stdout.decode().split("\n") if f.strip()]
        logger.debug("git diff --cached: found %d staged files", len(staged))
        changed.update(staged)
    else:
        logger.warning("git diff --cached failed: %s", stderr.decode())

    # Fallback: Get untracked files
    proc = await asyncio.create_subprocess_exec(
        "git", "ls-files", "--others", "--exclude-standard",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        untracked = [f.strip() for f in stdout.decode().split("\n") if f.strip()]
        logger.debug("git ls-files --others: found %d untracked files", len(untracked))
        changed.update(untracked)
    else:
        logger.warning("git ls-files --others failed: %s", stderr.decode())

    # Filter out apex/ (submodule) and .claude/ directories
    # - apex/: git submodule for orchestrator - workers should NOT modify it
    # - .claude/: OpenHands SDK creates settings.local.json in host workspace
    blocked_files = []
    filtered = []
    for f in changed:
        if f.startswith("apex/") or f.startswith(".claude/"):
            blocked_files.append(f)
        else:
            filtered.append(f)

    logger.debug("File filtering: detected=%d, blocked=%d (apex/, .claude/), allowed=%d",
                 len(changed), len(blocked_files), len(filtered))
    if blocked_files:
        logger.warning("Blocked files (apex/ submodule): %s", blocked_files[:5])
    if filtered:
        logger.debug("Allowed files: %s", filtered[:10])
    if filtered:
        logger.debug("Changed files: %s", filtered[:10])  # Log first 10

    # Apply baseline diff if provided (compare file hashes to detect actual changes)
    if baseline is not None:
        worker_changes = []
        unchanged_from_baseline = []

        for filepath in filtered:
            if filepath not in baseline:
                # File not in baseline = new file created by worker
                worker_changes.append(filepath)
                logger.debug("New file (not in baseline): %s", filepath)
            else:
                # File in baseline: check if content actually changed
                full_path = Path(workspace) / filepath
                if not full_path.exists():
                    # File was deleted - this is a change
                    worker_changes.append(filepath)
                    logger.debug("Deleted file (was in baseline): %s", filepath)
                else:
                    # Compare current hash with baseline hash
                    try:
                        current_content = full_path.read_bytes()
                        current_hash = hashlib.sha256(current_content).hexdigest()
                        baseline_hash = baseline[filepath]

                        if current_hash != baseline_hash:
                            # Content changed from baseline
                            worker_changes.append(filepath)
                            logger.debug("Modified file (hash changed): %s (was %s, now %s)",
                                       filepath, baseline_hash[:8], current_hash[:8])
                        else:
                            # Content unchanged from baseline - pre-existing dirty file that worker didn't touch
                            unchanged_from_baseline.append(filepath)
                            logger.debug("Unchanged file (same hash as baseline): %s", filepath)
                    except Exception as e:
                        logger.warning("Failed to hash file %s for baseline comparison: %s", filepath, e)
                        # On error, assume it was changed to be safe
                        worker_changes.append(filepath)

        logger.info("Baseline hash comparison:")
        logger.info("  - Total current dirty files: %d", len(filtered))
        logger.info("  - Unchanged from baseline: %d", len(unchanged_from_baseline))
        logger.info("  - Changed by worker (new + modified + deleted): %d", len(worker_changes))

        if unchanged_from_baseline:
            logger.debug("Pre-existing files (unchanged, excluded): %s", unchanged_from_baseline[:10])
        if worker_changes:
            logger.debug("Worker-introduced changes: %s", worker_changes[:10])

        return worker_changes

    # Legacy behavior: return all filtered files if no baseline
    return filtered
