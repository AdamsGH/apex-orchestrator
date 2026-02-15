"""APEX Node: validate."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

import litellm

from big_brain.config import config
from big_brain.graph.state import OrchestratorState, PhaseMetrics, TaskStatus
from big_brain.utils.cost_tracking import track_llm_cost
from big_brain.workers.git_isolation import cleanup_worktree, copy_worktree_files
from big_brain.workers.routing import get_orchestrator_model, litellm_model

logger = logging.getLogger(__name__)


async def validate_node(state: OrchestratorState) -> dict:
    """Validate all worker results and check for conflicts.

    Performs 4 checks:
    1. All workers succeeded (success=True)
    2. Changed files exist and are readable
    3. LLM code review via Sonnet
    4. Python syntax check for .py files

    Args:
        state: Current orchestrator state with results from workers

    Returns:
        Dict with validation_errors, retry_count, status, and messages
    """
    start_time = time.time()
    validation_errors: list[str] = []
    messages: list[str] = [f"Validating {len(state['results'])} worker results..."]
    updated_results: dict[int, WorkerResult] = {}  # Track results updates for reducer
    
    # Check 1: All workers succeeded
    for subtask_id, result in state["results"].items():
        if not result["success"]:
            error_msg = f"Subtask {subtask_id} failed: {result['error']}"
            validation_errors.append(error_msg)
            messages.append(f"❌ {error_msg}")
    
    if validation_errors:
        logger.warning(f"Worker failures detected: {validation_errors}")
        return {
            "validation_errors": validation_errors,
            "retry_count": 1,
            "status": TaskStatus.FAILED,
            "messages": messages,
        }
    
    messages.append("✅ All workers succeeded")
    
    # Copy worktree files before validation
    # Collect worktree paths from subtasks
    worktrees: dict[str, str] = {}
    for subtask in state.get("subtasks", []):
        worktree_path = subtask.get("worktree_path")
        if worktree_path and worktree_path != config.workspace_root:
            worktrees[str(subtask["id"])] = worktree_path
    
    # Copy all worktree changes into main workspace (without git operations)
    if worktrees:
        messages.append(f"Copying files from {len(worktrees)} worktrees into main workspace...")
        try:
            copied_files_by_worktree = await copy_worktree_files(config.workspace_root, worktrees)
            
            # Count total copied files
            total_copied = sum(len(files) for files in copied_files_by_worktree.values())

            # CRITICAL: If no files were copied, check for subtasks with empty changed_files
            # This likely means the agent didn't use FileEditorTool - mark them as failed
            if total_copied == 0:
                empty_subtasks = [
                    sid for sid, result in state["results"].items()
                    if result["success"] and not result["changed_files"]
                ]
                if empty_subtasks:
                    for sid in empty_subtasks:
                        updated_results[sid] = {
                            **state["results"][sid],
                            "success": False,
                            "error": "Worker reported success but produced no file changes",
                        }
                    messages.append(f"⚠️ {len(empty_subtasks)} subtasks produced no files — marking as failed for retry")
                    logger.warning(f"Marked {len(empty_subtasks)} subtasks as failed due to empty changed_files: {empty_subtasks}")
            else:
                messages.append(f"✅ Copied {total_copied} files from worktrees")
                logger.info(f"Successfully copied files from worktrees: {copied_files_by_worktree}")

            # Build updated results to return via reducer (don't mutate state directly)
            for subtask_id, copied_files in copied_files_by_worktree.items():
                # Only update if files were actually copied (prevents overwriting with empty lists)
                if copied_files and int(subtask_id) in state["results"]:
                    updated_results[int(subtask_id)] = {
                        **state["results"][int(subtask_id)],
                        "changed_files": copied_files,
                    }
        except Exception as e:
            error_msg = f"Failed to copy worktree files: {str(e)}"
            validation_errors.append(error_msg)
            messages.append(f"❌ {error_msg}")
            logger.error(error_msg, exc_info=True)
            return {
                "validation_errors": validation_errors,
                "retry_count": 1,
                "status": TaskStatus.FAILED,
                "messages": messages,
            }
        
        # Merge updated results into return value if any files were copied
        if updated_results:
            logger.info(f"Updated changed_files for {len(updated_results)} subtasks via reducer")
    else:
        messages.append("No worktrees to copy (workers used main workspace)")
    
    # Normalize file paths in results after merge
    # After merge_worktrees, file paths may still be relative to worktree paths
    # Convert them to be relative to config.workspace_root
    workspace_root = Path(config.workspace_root)
    
    for subtask_id, result in state["results"].items():
        normalized_files: list[str] = []
        
        for file_path in result["changed_files"]:
            file_path_obj = Path(file_path)
            
            # Handle absolute paths
            if file_path_obj.is_absolute():
                try:
                    # Convert to relative path from workspace_root
                    normalized_path = file_path_obj.relative_to(workspace_root)
                    normalized_files.append(str(normalized_path))
                except ValueError:
                    # Path is outside workspace_root, keep as-is
                    logger.warning(f"File path outside workspace: {file_path}")
                    normalized_files.append(file_path)
            else:
                # Handle relative paths that may be relative to worktree
                # Check if path contains worktree directory pattern
                if '.apex-worktree-' in file_path:
                    # Extract the actual file path after the worktree directory
                    # Pattern: .apex-worktree-{id}/path/to/file -> path/to/file
                    parts = file_path.split('/')
                    worktree_idx = next((i for i, p in enumerate(parts) if '.apex-worktree-' in p), None)
                    if worktree_idx is not None and worktree_idx + 1 < len(parts):
                        # Take everything after the worktree directory
                        normalized_path = '/'.join(parts[worktree_idx + 1:])
                        normalized_files.append(normalized_path)
                    else:
                        normalized_files.append(file_path)
                else:
                    # Already relative to workspace_root
                    normalized_files.append(file_path)
        
        # Update the result with normalized paths
        result["changed_files"] = normalized_files
    
    # Collect all changed files (now normalized)
    changed_files: list[str] = []
    for result in state["results"].values():
        changed_files.extend(result["changed_files"])
    
    changed_files = list(set(changed_files))  # Deduplicate
    
    # Filter out .apex-worktree-* directories and binary files
    binary_extensions = {
        '.png', '.jpg', '.jpeg', '.gif', '.bmp', '.ico', '.svg', '.webp',
        '.pdf', '.zip', '.tar', '.gz', '.bz2', '.xz', '.7z', '.rar',
        '.exe', '.dll', '.so', '.dylib', '.bin', '.dat',
        '.mp4', '.avi', '.mov', '.mkv', '.webm', '.mp3', '.wav', '.ogg',
        '.db', '.sqlite', '.sqlite3',
    }
    
    filtered_files: list[str] = []
    skipped_files: list[str] = []
    
    for file_path in changed_files:
        # Skip .apex-worktree-* directories
        if '.apex-worktree-' in file_path:
            skipped_files.append(f"{file_path} (worktree directory)")
            continue
        
        # Skip binary files by extension
        path_obj = Path(file_path)
        if path_obj.suffix.lower() in binary_extensions:
            skipped_files.append(f"{file_path} (binary file)")
            continue
        
        # Check if it's actually a file (not a directory)
        full_path = Path(config.workspace_root) / file_path
        if full_path.exists() and not full_path.is_file():
            skipped_files.append(f"{file_path} (directory)")
            continue
        
        filtered_files.append(file_path)
    
    if skipped_files:
        messages.append(f"Skipped {len(skipped_files)} non-text items: {', '.join(skipped_files[:5])}")
    
    messages.append(f"Validating {len(filtered_files)} text files: {filtered_files}")
    
    # Check 2: Files exist and read content
    file_contents: dict[str, str] = {}
    for file_path in filtered_files:
        try:
            full_path = Path(config.workspace_root) / file_path
            if not full_path.exists():
                error_msg = f"File not found: {file_path}"
                validation_errors.append(error_msg)
                messages.append(f"❌ {error_msg}")
                continue
            
            # Double-check it's a file before reading
            if not full_path.is_file():
                logger.warning(f"Skipping non-file path: {file_path}")
                continue

            content = full_path.read_text(encoding="utf-8")
            file_contents[file_path] = content
        except Exception as e:
            error_msg = f"Failed to read {file_path}: {str(e)}"
            validation_errors.append(error_msg)
            messages.append(f"❌ {error_msg}")
    
    if validation_errors:
        logger.warning(f"File read errors: {validation_errors}")
        return {
            "validation_errors": validation_errors,
            "retry_count": 1,
            "status": TaskStatus.FAILED,
            "messages": messages,
        }
    
    messages.append("✅ All files readable")
    
    # Check 3: Python syntax check for .py files
    py_files = [f for f in changed_files if f.endswith(".py")]
    for py_file in py_files:
        try:
            full_py_path = str(Path(config.workspace_root) / py_file)
            result = await asyncio.create_subprocess_exec(
                "python",
                "-m",
                "py_compile",
                full_py_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await result.communicate()

            if result.returncode != 0:
                error_msg = f"Syntax error in {py_file}: {stderr.decode()}"
                validation_errors.append(error_msg)
                messages.append(f"❌ {error_msg}")
        except Exception as e:
            logger.warning(f"Failed to check syntax for {py_file}: {e}")
    
    if validation_errors:
        logger.warning(f"Syntax errors detected: {validation_errors}")
        return {
            "validation_errors": validation_errors,
            "retry_count": 1,
            "status": TaskStatus.FAILED,
            "messages": messages,
        }
    
    messages.append("✅ Python syntax valid")
    
    # Check 4: LLM code review
    llm_metrics = None
    try:
        review_result, llm_metrics = await _llm_code_review(
            task_description=state["task_description"],
            file_contents=file_contents,
        )

        if not review_result["approved"]:
            # Convert errors to strings (LLM may return dict or str)
            for error in review_result["errors"]:
                error_str = error if isinstance(error, str) else str(error)
                validation_errors.append(error_str)
                messages.append(f"❌ {error_str}")
            for suggestion in review_result["suggestions"]:
                suggestion_str = suggestion if isinstance(suggestion, str) else str(suggestion)
                messages.append(f"💡 {suggestion_str}")
        else:
            messages.append("✅ LLM code review passed")
            for suggestion in review_result["suggestions"]:
                suggestion_str = suggestion if isinstance(suggestion, str) else str(suggestion)
                messages.append(f"💡 {suggestion_str}")

    except Exception as e:
        logger.error(f"LLM code review failed: {e}")
        error_msg = f"Code review error: {str(e)}"
        validation_errors.append(error_msg)
        messages.append(f"❌ {error_msg}")
    
    # Determine next step
    duration = time.time() - start_time

    # Create phase metrics if LLM review was performed
    phase_metrics_dict = {}
    if llm_metrics:
        phase_metric: PhaseMetrics = {
            "tokens_used": llm_metrics["total_tokens"],
            "prompt_tokens": llm_metrics["prompt_tokens"],
            "completion_tokens": llm_metrics["completion_tokens"],
            "cost": llm_metrics["total_cost"],
            "duration": duration,
            "model": llm_metrics["model"],
            "call_count": llm_metrics["call_count"],
        }
        phase_metrics_dict = {"validate": phase_metric}

    if validation_errors:
        # retry_count uses operator.add; if accumulated + 1 >= max, route will go to "fail"
        will_fail = (state.get("retry_count", 0) + 1) >= config.worker.max_retries
        
        # If this is the final failure, cleanup all worktrees
        if will_fail:
            workspace = config.workspace_root
            subtasks = state.get("subtasks", [])
            for subtask in subtasks:
                worktree_path = subtask.get("worktree_path")
                if worktree_path and worktree_path != workspace:
                    try:
                        await cleanup_worktree(worktree_path, workspace)
                        logger.info("Cleaned up worktree for subtask %d (validation failed)", subtask["id"])
                    except Exception as e:
                        logger.warning("Failed to cleanup worktree %s: %s", worktree_path, e)
            messages.append("🧹 Cleaned up all worktrees (task failed)")
        
        result = {
            "validation_errors": validation_errors,
            "retry_count": 1,
            "status": TaskStatus.FAILED if will_fail else TaskStatus.EXECUTING,
            "messages": messages,
            "phase_metrics": phase_metrics_dict,
        }
        # Include updated results if any were modified
        if updated_results:
            result["results"] = updated_results
        return result

    messages.append("✅ All validations passed")
    result = {
        "validation_errors": [],
        "retry_count": 0,
        "status": TaskStatus.COMMITTING,
        "messages": messages,
        "phase_metrics": phase_metrics_dict,
    }
    # Include updated results if any were modified
    if updated_results:
        result["results"] = updated_results
    return result


async def _llm_code_review(
    task_description: str,
    file_contents: dict[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Call LLM via LiteLLM for code review.

    Returns:
        Tuple of (review_result, metrics)

    Args:
        task_description: Original task description
        file_contents: Mapping of file paths to their content

    Returns:
        Dict with approved (bool), errors (list), suggestions (list)
    """
    if not config.models.api_key:
        raise ValueError("OPENROUTER_API_KEY not set")

    # Load validate prompt
    prompt_path = config.prompts_dir / "validate.md"
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt not found: {prompt_path}")

    prompt_template = prompt_path.read_text(encoding="utf-8")

    # Format changes for the prompt
    changes_text = "\n\n".join(
        f"## {path}\n```\n{content}\n```"
        for path, content in file_contents.items()
    )

    prompt = prompt_template.format(
        task_description=task_description,
        changes=changes_text,
    )

    # Use Haiku for LLM validation (faster and cheaper than Sonnet)
    model = litellm_model(config.models.worker_cheap)
    model_name = config.models.worker_cheap

    logger.info("LLM validation starting with model: %s", model)

    # Track LLM costs during validation
    # Note: litellm.success_callback doesn't work with acompletion, so we extract metrics directly
    response = await litellm.acompletion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        api_key=config.models.api_key,
        api_base=config.models.base_url,
        temperature=0.3,
        max_tokens=config.validation.max_tokens,
        timeout=config.validation.timeout,
        drop_params=config.litellm.drop_params,
    )

    # Extract metrics directly from response (success_callback doesn't work with acompletion)
    usage = response.usage if hasattr(response, 'usage') else None
    if usage:
        prompt_tokens = getattr(usage, 'prompt_tokens', 0)
        completion_tokens = getattr(usage, 'completion_tokens', 0)
        total_tokens = prompt_tokens + completion_tokens

        # Calculate cost
        try:
            cost = litellm.completion_cost(completion_response=response)
        except Exception:
            cost = 0.0

        metrics = {
            "total_tokens": total_tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_cost": cost,
            "call_count": 1,
            "model_calls": {model_name: 1},
            "model": model_name,
        }
        logger.info(f"Validate metrics: tokens={total_tokens} [{prompt_tokens}+{completion_tokens}], cost=${cost:.4f}")
    else:
        logger.warning("No usage data in validate response")
        metrics = {"total_tokens": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_cost": 0.0, "call_count": 0, "model_calls": {}, "model": model_name}

    logger.info("LLM validation completed successfully (tokens=%d, cost=$%.4f)", metrics["total_tokens"], metrics["total_cost"])

    content = response.choices[0].message.content

    # Parse JSON response
    try:
        # Try to extract JSON from markdown code block (fallback for models
        # that wrap JSON in ```json ... ```)
        json_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", content, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
        else:
            json_str = content

        review = json.loads(json_str)
        review_result = {
            "approved": review.get("approved", False),
            "errors": review.get("errors", []),
            "suggestions": review.get("suggestions", []),
        }
        return review_result, metrics
    except json.JSONDecodeError as e:
        logger.error("Failed to parse LLM response: %s", content)
        raise ValueError(f"Invalid JSON in LLM response: {e}")


def should_retry(state: OrchestratorState) -> str:
    """Determine next step based on validation results.
    
    Args:
        state: Current orchestrator state
        
    Returns:
        'commit' if no errors, 'fail' if max retries exceeded, 'retry' otherwise
    """
    if len(state["validation_errors"]) == 0:
        return "commit"
    
    if state["retry_count"] >= config.worker.max_retries:
        return "fail"
    
    return "retry"
