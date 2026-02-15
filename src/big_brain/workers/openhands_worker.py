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
    from openhands.sdk import LLM, Agent, Conversation, Tool, register_tool
    from openhands.tools.file_editor import FileEditorTool
    from openhands.tools.terminal import TerminalTool

    # Lazy tool registration - only on first worker execution
    global _TOOLS_REGISTERED
    if not _TOOLS_REGISTERED:
        logger.debug("Registering OpenHands tools...")
        try:
            register_tool("FileEditorTool", FileEditorTool)
            register_tool("TerminalTool", TerminalTool)
            _TOOLS_REGISTERED = True
            logger.debug("✓ OpenHands tools registered")
        except Exception as e:
            logger.error("Failed to register OpenHands tools: %s", e, exc_info=True)
            raise

    subtask_id = subtask["id"]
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
        loop = asyncio.get_event_loop()

        # Run OpenHands conversation and extract files from conversation object
        # Note: OpenHands SDK doesn't use litellm callbacks directly, so we extract metrics manually
        try:
            conversation, conversation_files = await asyncio.wait_for(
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

        # Extract metrics from OpenHands conversation object
        metrics = _extract_conversation_metrics(conversation, model_id, subtask_id)
        tokens_used = metrics["total_tokens"]
        prompt_tokens = metrics["prompt_tokens"]
        completion_tokens = metrics["completion_tokens"]
        cost = metrics["total_cost"]
        call_count = metrics["call_count"]

        # Get changed files from git (workspace detection) with baseline diff
        # Pass baseline state to exclude pre-existing dirty files
        git_files = await _detect_changed_files(workspace, baseline=baseline_state)

        # Merge files from both sources (conversation object + git detection)
        # Use set union to avoid duplicates
        changed_files = list(set(conversation_files) | set(git_files))

        # Log both sources and merged result
        logger.info("Subtask %d: File detection results:", subtask_id)
        logger.info("  - Conversation API: %d files", len(conversation_files))
        if conversation_files:
            logger.debug("    Conversation files: %s", conversation_files[:10])
        logger.info("  - Git detection: %d files", len(git_files))
        if git_files:
            logger.debug("    Git files: %s", git_files[:10])
        logger.info("  - Merged (unique): %d files", len(changed_files))
        if changed_files:
            logger.debug("    Merged files: %s", changed_files[:10])

        # CRITICAL: If worker reports success but no files changed,
        # the agent likely described changes without using FileEditorTool.
        # Mark as FAILED so retry logic can re-attempt with stronger prompt.
        if not changed_files and files:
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
    parts = [
        "🔧 CRITICAL TOOL USAGE REQUIREMENTS:",
        "• You MUST use FileEditorTool to write/edit files",
        "• Do NOT describe changes in text - actually implement them using FileEditorTool",
        "• Use FileEditorTool for EVERY file modification",
        "• Do NOT just explain what needs to be done - DO IT with FileEditorTool",
        "",
        description,
    ]

    # Add validation feedback if this is a retry
    if validation_feedback:
        # Check if the error is about not using FileEditorTool
        has_no_files_error = any("without modifying" in str(err).lower() for err in validation_feedback)

        if has_no_files_error:
            parts.append("\n🚨 CRITICAL: Your previous attempt FAILED because you did NOT use FileEditorTool.")
            parts.append("You MUST call FileEditorTool.create() or FileEditorTool.edit() to write files.")
            parts.append("Do NOT just describe changes — EXECUTE them with the tool.")
            parts.append("\n⚠️ PREVIOUS ATTEMPT ERRORS:")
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


def _extract_conversation_files(conversation: Any) -> list[str]:
    """Extract file changes from OpenHands Conversation object.
    
    Tries multiple APIs in order to extract file changes:
    1. file_changes attribute
    2. modified_files/created_files attributes
    3. get_file_changes() method
    4. export() method
    
    Args:
        conversation: OpenHands Conversation object after run() completes
        
    Returns:
        List of file paths that were changed (or empty list if extraction fails)
    """
    files = []
    api_used = None
    
    # Strategy 1: Check file_changes attribute
    if hasattr(conversation, 'file_changes'):
        try:
            file_changes = getattr(conversation, 'file_changes')
            if file_changes:
                # file_changes might be a dict, list, or other structure
                if isinstance(file_changes, dict):
                    files = list(file_changes.keys())
                    api_used = "file_changes (dict)"
                elif isinstance(file_changes, list):
                    # List might contain file paths or file objects
                    for item in file_changes:
                        if isinstance(item, str):
                            files.append(item)
                        elif hasattr(item, 'path'):
                            files.append(item.path)
                        elif hasattr(item, 'file'):
                            files.append(item.file)
                    api_used = "file_changes (list)"
                
                if files:
                    logger.info("Extracted %d files from conversation.file_changes", len(files))
                    logger.debug("Files from file_changes: %s", files[:10])
        except Exception as e:
            logger.debug("Failed to extract from file_changes: %s", e)
    
    # Strategy 2: Check modified_files and created_files attributes
    if not files:
        try:
            modified = []
            created = []
            
            if hasattr(conversation, 'modified_files'):
                modified_files = getattr(conversation, 'modified_files')
                if isinstance(modified_files, list):
                    modified = [f if isinstance(f, str) else getattr(f, 'path', str(f)) for f in modified_files]
                elif isinstance(modified_files, dict):
                    modified = list(modified_files.keys())
            
            if hasattr(conversation, 'created_files'):
                created_files = getattr(conversation, 'created_files')
                if isinstance(created_files, list):
                    created = [f if isinstance(f, str) else getattr(f, 'path', str(f)) for f in created_files]
                elif isinstance(created_files, dict):
                    created = list(created_files.keys())
            
            files = list(set(modified + created))
            if files:
                api_used = "modified_files/created_files"
                logger.info("Extracted %d files from conversation.modified_files/created_files", len(files))
                logger.debug("Files from modified/created: %s", files[:10])
        except Exception as e:
            logger.debug("Failed to extract from modified_files/created_files: %s", e)
    
    # Strategy 3: Try get_file_changes() method
    if not files and hasattr(conversation, 'get_file_changes'):
        try:
            method = getattr(conversation, 'get_file_changes')
            if callable(method):
                result = method()
                if result:
                    if isinstance(result, dict):
                        files = list(result.keys())
                    elif isinstance(result, list):
                        files = [f if isinstance(f, str) else getattr(f, 'path', str(f)) for f in result]
                    
                    if files:
                        api_used = "get_file_changes()"
                        logger.info("Extracted %d files from conversation.get_file_changes()", len(files))
                        logger.debug("Files from get_file_changes(): %s", files[:10])
        except Exception as e:
            logger.debug("Failed to call get_file_changes(): %s", e)
    
    # Strategy 4: Try export() method
    if not files and hasattr(conversation, 'export'):
        try:
            method = getattr(conversation, 'export')
            if callable(method):
                result = method()
                if result and isinstance(result, dict):
                    # export() might return a dict with various data
                    # Look for file-related keys
                    for key in ['files', 'changed_files', 'modified_files', 'file_changes']:
                        if key in result:
                            file_data = result[key]
                            if isinstance(file_data, list):
                                files = [f if isinstance(f, str) else getattr(f, 'path', str(f)) for f in file_data]
                            elif isinstance(file_data, dict):
                                files = list(file_data.keys())
                            
                            if files:
                                api_used = f"export()['{key}']"
                                logger.info("Extracted %d files from conversation.export()['%s']", len(files), key)
                                logger.debug("Files from export(): %s", files[:10])
                                break
        except Exception as e:
            logger.debug("Failed to call export(): %s", e)
    
    # Log result
    if files:
        logger.info("Successfully extracted %d files using API: %s", len(files), api_used)
    else:
        logger.warning("No files extracted from conversation object (all APIs failed or returned empty)")
    
    return files


def _run_conversation(conversation: Any, prompt: str) -> tuple[Any, list[str]]:
    """Run an OpenHands conversation synchronously and extract file changes.

    Args:
        conversation: OpenHands Conversation object
        prompt: Task prompt to send

    Returns:
        Tuple of (conversation object, list of changed file paths from conversation)
    """
    logger.debug("Sending message to agent (%d chars)", len(prompt))
    conversation.send_message(prompt)

    logger.debug("Running conversation...")
    conversation.run()
    logger.debug("Conversation completed")

    # Extract file changes from conversation object
    conversation_files = _extract_conversation_files(conversation)
    logger.debug("Extracted %d files from conversation object", len(conversation_files))

    return conversation, conversation_files


def _extract_conversation_metrics(conversation: Any, model_id: str, subtask_id: int) -> dict[str, Any]:
    """Extract cost and usage metrics from OpenHands Conversation object.

    OpenHands SDK doesn't use litellm callbacks directly, so we need to extract
    metrics manually from the conversation object after it completes.

    Args:
        conversation: OpenHands Conversation object after run() completes
        model_id: Model identifier for fallback cost estimation
        subtask_id: Subtask ID for logging

    Returns:
        Dict with total_tokens, prompt_tokens, completion_tokens, total_cost, call_count
    """
    import litellm

    logger.debug("Subtask %d: Extracting metrics from conversation object", subtask_id)

    # Try to extract metrics from conversation object
    # Check common attribute names that OpenHands might use
    total_tokens = 0
    prompt_tokens = 0
    completion_tokens = 0
    total_cost = 0.0
    call_count = 0

    # Strategy 1: Check for metrics/usage attributes
    for attr_name in ["metrics", "usage", "stats", "total_usage", "_usage"]:
        if hasattr(conversation, attr_name):
            metrics_obj = getattr(conversation, attr_name)
            logger.debug("Subtask %d: Found attribute '%s': %s", subtask_id, attr_name, type(metrics_obj))

            # Try to extract token counts
            if hasattr(metrics_obj, "total_tokens"):
                total_tokens = getattr(metrics_obj, "total_tokens", 0)
            if hasattr(metrics_obj, "prompt_tokens"):
                prompt_tokens = getattr(metrics_obj, "prompt_tokens", 0)
            if hasattr(metrics_obj, "completion_tokens"):
                completion_tokens = getattr(metrics_obj, "completion_tokens", 0)

            # Try to extract cost
            if hasattr(metrics_obj, "total_cost"):
                total_cost = getattr(metrics_obj, "total_cost", 0.0)
            elif hasattr(metrics_obj, "cost"):
                total_cost = getattr(metrics_obj, "cost", 0.0)

            # Try to extract call count
            if hasattr(metrics_obj, "call_count"):
                call_count = getattr(metrics_obj, "call_count", 0)
            elif hasattr(metrics_obj, "num_calls"):
                call_count = getattr(metrics_obj, "num_calls", 0)

            if total_tokens > 0 or total_cost > 0:
                logger.info(
                    "Subtask %d: Extracted metrics from '%s': tokens=%d [%d+%d], cost=$%.4f, calls=%d",
                    subtask_id, attr_name, total_tokens, prompt_tokens, completion_tokens, total_cost, call_count
                )
                break

    # Strategy 2: Check conversation history for messages
    if total_tokens == 0 and hasattr(conversation, "history"):
        history = getattr(conversation, "history", [])
        logger.debug("Subtask %d: Checking conversation history (%d messages)", subtask_id, len(history))

        for msg in history:
            # Try to extract usage from individual messages
            if hasattr(msg, "usage"):
                usage = getattr(msg, "usage")
                if usage:
                    prompt_tokens += getattr(usage, "prompt_tokens", 0)
                    completion_tokens += getattr(usage, "completion_tokens", 0)
                    call_count += 1

        total_tokens = prompt_tokens + completion_tokens
        if total_tokens > 0:
            logger.info(
                "Subtask %d: Extracted metrics from history: tokens=%d [%d+%d], calls=%d",
                subtask_id, total_tokens, prompt_tokens, completion_tokens, call_count
            )

    # Strategy 3: Fallback estimation if no metrics found
    if total_tokens == 0:
        logger.warning(
            "Subtask %d: No metrics found in conversation object, using fallback estimation",
            subtask_id
        )

        # Estimate based on conversation content
        # Check for messages in conversation
        estimated_chars = 0
        if hasattr(conversation, "history"):
            history = getattr(conversation, "history", [])
            for msg in history:
                if hasattr(msg, "content"):
                    content = getattr(msg, "content", "")
                    if isinstance(content, str):
                        estimated_chars += len(content)

        # Rough estimation: ~4 chars per token
        total_tokens = estimated_chars // 4 if estimated_chars > 0 else 1000
        # Assume 60/40 split for prompt/completion
        prompt_tokens = int(total_tokens * 0.6)
        completion_tokens = int(total_tokens * 0.4)
        call_count = 1

        logger.info(
            "Subtask %d: Estimated metrics from content: tokens=%d [%d+%d] from %d chars",
            subtask_id, total_tokens, prompt_tokens, completion_tokens, estimated_chars
        )

    # Calculate cost if not already available
    if total_cost == 0.0 and total_tokens > 0:
        try:
            # Use litellm to estimate cost based on model and token counts
            # Create a mock response object for cost calculation
            class MockUsage:
                def __init__(self, prompt_tokens: int, completion_tokens: int):
                    self.prompt_tokens = prompt_tokens
                    self.completion_tokens = completion_tokens
                    self.total_tokens = prompt_tokens + completion_tokens

            class MockResponse:
                def __init__(self, model: str, usage: MockUsage):
                    self.model = model
                    self.usage = usage

            # Remove openrouter/ prefix for cost calculation
            model_for_cost = model_id.replace("openrouter/", "")
            mock_response = MockResponse(model_for_cost, MockUsage(prompt_tokens, completion_tokens))

            total_cost = litellm.completion_cost(completion_response=mock_response)
            logger.info("Subtask %d: Calculated cost using litellm: $%.4f", subtask_id, total_cost)
        except Exception as e:
            logger.warning("Subtask %d: Failed to calculate cost: %s", subtask_id, e)
            # Fallback: use rough pricing estimates
            # Assume $3/1M input, $15/1M output for Claude Sonnet
            total_cost = (prompt_tokens * 3.0 / 1_000_000) + (completion_tokens * 15.0 / 1_000_000)
            logger.info("Subtask %d: Using fallback cost estimate: $%.4f", subtask_id, total_cost)

    logger.info(
        "Subtask %d: Final metrics: tokens=%d [%d+%d], cost=$%.4f, calls=%d",
        subtask_id, total_tokens, prompt_tokens, completion_tokens, total_cost, call_count
    )

    return {
        "total_tokens": total_tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_cost": total_cost,
        "call_count": max(call_count, 1),  # Ensure at least 1 call
    }


async def _capture_baseline_state(workspace: str) -> set[str]:
    """Capture baseline state of workspace before worker execution.
    
    This captures all currently dirty/changed files so we can later
    determine which files were actually changed by the worker.
    
    Args:
        workspace: Path to workspace directory.
    
    Returns:
        Set of file paths that are currently dirty/changed.
    """
    baseline = set()
    
    logger.debug("Capturing baseline state in workspace: %s", workspace)
    
    # Capture all dirty files using git status --porcelain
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
            if len(line) >= 3:
                filename = line[3:].strip()
                # Handle renames: "R  old -> new" -> extract "new"
                if " -> " in filename:
                    filename = filename.split(" -> ")[1].strip()
                if filename:
                    baseline.add(filename)
    else:
        logger.warning("Baseline capture: git status failed: %s", stderr.decode())
    
    # Also capture unstaged changes
    proc = await asyncio.create_subprocess_exec(
        "git", "diff", "--name-only", "HEAD",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        tracked = [f.strip() for f in stdout.decode().split("\n") if f.strip()]
        baseline.update(tracked)
    else:
        logger.warning("Baseline capture: git diff failed: %s", stderr.decode())
    
    # Capture staged files
    proc = await asyncio.create_subprocess_exec(
        "git", "diff", "--cached", "--name-only",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        staged = [f.strip() for f in stdout.decode().split("\n") if f.strip()]
        baseline.update(staged)
    else:
        logger.warning("Baseline capture: git diff --cached failed: %s", stderr.decode())
    
    # Capture untracked files
    proc = await asyncio.create_subprocess_exec(
        "git", "ls-files", "--others", "--exclude-standard",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=workspace,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode == 0:
        untracked = [f.strip() for f in stdout.decode().split("\n") if f.strip()]
        baseline.update(untracked)
    else:
        logger.warning("Baseline capture: git ls-files --others failed: %s", stderr.decode())
    
    logger.info("Baseline state captured: %d pre-existing dirty files", len(baseline))
    if baseline:
        logger.debug("Baseline dirty files: %s", sorted(list(baseline))[:10])
    
    return baseline


async def _detect_changed_files(workspace: str, baseline: set[str] | None = None) -> list[str]:
    """Detect files changed in the workspace via git, excluding baseline dirty files.

    Detects both modified tracked files and new untracked files.
    Filters out files in apex/ directory (orchestrator should not edit itself).
    
    When baseline is provided, only returns files that were NOT in the baseline,
    i.e., files that were actually changed by the worker, not pre-existing dirty files.
    
    Args:
        workspace: Path to workspace directory.
        baseline: Set of files that were dirty before worker execution.
            If None, returns all changed files (legacy behavior).
    
    Returns:
        List of changed file paths (excluding baseline if provided).
    """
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
    
    # Apply baseline diff if provided
    if baseline is not None:
        # Only return files that are NOT in the baseline
        # These are files that were changed by the worker
        worker_changes = [f for f in filtered if f not in baseline]
        pre_existing = [f for f in filtered if f in baseline]
        
        logger.info("Baseline diff analysis:")
        logger.info("  - Total current dirty files: %d", len(filtered))
        logger.info("  - Pre-existing dirty files: %d", len(pre_existing))
        logger.info("  - Worker-introduced changes: %d", len(worker_changes))
        
        if pre_existing:
            logger.debug("Pre-existing dirty files (excluded): %s", pre_existing[:10])
        if worker_changes:
            logger.debug("Worker-introduced changes: %s", worker_changes[:10])
        
        return worker_changes
    
    # Legacy behavior: return all filtered files if no baseline
    return filtered
