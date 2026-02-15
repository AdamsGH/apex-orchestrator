"""APEX Node: validate."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import HumanMessage

from big_brain.config import config
from big_brain.graph.state import OrchestratorState, PhaseMetrics, TaskStatus, SubTaskStatus, WorkerResult, SubTask
from big_brain.utils.llm import UsageTrackingCallback, create_llm, get_model_pricing
from big_brain.workers.git_isolation import cleanup_worktree, cleanup_all_worktrees, copy_worktree_files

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
    updated_subtasks: list[dict] = []  # Track subtask status updates
    
    # Check 1: Separate succeeded and failed workers
    failed_subtask_ids: list[int] = []
    succeeded_subtask_ids: list[int] = []
    for subtask_id, result in state["results"].items():
        if not result["success"]:
            error_msg = f"Subtask {subtask_id} failed: {result['error']}"
            validation_errors.append(error_msg)
            messages.append(f"❌ {error_msg}")
            failed_subtask_ids.append(subtask_id)
        else:
            succeeded_subtask_ids.append(subtask_id)

    if validation_errors:
        logger.warning(f"Worker failures detected: {validation_errors}")
        workspace = config.workspace_root
        subtasks = state.get("subtasks", [])

        # CRITICAL: Copy files from SUCCEEDED worktrees before cleanup
        # This preserves completed work for retry continuity
        if succeeded_subtask_ids:
            succeeded_worktrees: dict[str, str] = {}
            for subtask in subtasks:
                sid = subtask["id"]
                worktree_path = subtask.get("worktree_path")
                if sid in succeeded_subtask_ids and worktree_path and worktree_path != workspace and Path(worktree_path).exists():
                    succeeded_worktrees[str(sid)] = worktree_path

            if succeeded_worktrees:
                try:
                    copied = await copy_worktree_files(workspace, succeeded_worktrees)
                    total_copied = sum(len(files) for files in copied.values())
                    messages.append(f"✅ Copied {total_copied} files from {len(succeeded_worktrees)} succeeded worktrees")
                    logger.info("Copied files from succeeded worktrees: %s", copied)

                    # Commit succeeded files so retry worktrees include them
                    all_copied = [f for files in copied.values() for f in files]
                    if all_copied:
                        proc = await asyncio.create_subprocess_exec(
                            "git", "add", *all_copied,
                            cwd=workspace,
                            stdout=asyncio.subprocess.PIPE,
                            stderr=asyncio.subprocess.PIPE,
                        )
                        await proc.communicate()
                        proc = await asyncio.create_subprocess_exec(
                            "git", "commit", "-m", "apex: interim commit (partial success)",
                            cwd=workspace,
                            stdout=asyncio.subprocess.PIPE,
                            stderr=asyncio.subprocess.PIPE,
                        )
                        await proc.communicate()
                        logger.info("Committed %d files from succeeded subtasks for retry continuity", len(all_copied))

                    # Update results for succeeded subtasks with copied files
                    for wt_id, copied_files in copied.items():
                        if copied_files and int(wt_id) in state["results"]:
                            updated_results[int(wt_id)] = {
                                **state["results"][int(wt_id)],
                                "changed_files": copied_files,
                            }
                except Exception as e:
                    logger.error("Failed to copy succeeded worktree files: %s", e, exc_info=True)
                    messages.append(f"⚠️ Failed to copy succeeded files: {e}")

        # Cleanup ALL worktrees
        for subtask in subtasks:
            worktree_path = subtask.get("worktree_path")
            if worktree_path and worktree_path != workspace:
                try:
                    await cleanup_worktree(worktree_path, workspace)
                except Exception as e:
                    logger.warning("Failed to cleanup worktree %s: %s", worktree_path, e)
        messages.append("🧹 Cleaned up all worktrees (worker failures)")

        # Increment retry count and check if max retries exceeded
        new_retry_count = state.get("retry_count", 0) + 1
        will_fail = new_retry_count >= config.worker.max_retries

        result_dict: dict[str, Any] = {
            "validation_errors": validation_errors,
            "retry_count": new_retry_count,
            "status": TaskStatus.FAILED if will_fail else TaskStatus.EXECUTING,
            "messages": messages,
        }
        if updated_results:
            result_dict["results"] = updated_results
        return result_dict
    
    messages.append("✅ All workers succeeded")
    
    # Copy worktree files before validation
    # Only collect worktrees that actually exist (previous waves' worktrees are already cleaned up)
    worktrees: dict[str, str] = {}
    for subtask in state.get("subtasks", []):
        worktree_path = subtask.get("worktree_path")
        if worktree_path and worktree_path != config.workspace_root and Path(worktree_path).exists():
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
                
                # Stage and commit copied files so retry worktrees include them
                all_copied = [f for files in copied_files_by_worktree.values() for f in files]
                if all_copied:
                    proc = await asyncio.create_subprocess_exec(
                        "git", "add", *all_copied,
                        cwd=config.workspace_root,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                    )
                    await proc.communicate()
                    proc = await asyncio.create_subprocess_exec(
                        "git", "commit", "-m", "apex: interim commit for retry",
                        cwd=config.workspace_root,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                    )
                    await proc.communicate()
                    logger.info("Committed %d files for retry continuity", len(all_copied))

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
            
            # Cleanup worktrees on copy failure
            workspace = config.workspace_root
            subtasks = state.get("subtasks", [])
            for subtask in subtasks:
                worktree_path = subtask.get("worktree_path")
                if worktree_path and worktree_path != workspace:
                    try:
                        await cleanup_worktree(worktree_path, workspace)
                        logger.info("Cleaned up worktree for subtask %d (copy failed)", subtask["id"])
                    except Exception as cleanup_err:
                        logger.warning("Failed to cleanup worktree %s: %s", worktree_path, cleanup_err)
            messages.append("🧹 Cleaned up all worktrees (copy failed)")
            
            return {
                "validation_errors": validation_errors,
                "retry_count": 1,
                "status": TaskStatus.FAILED,
                "messages": messages,
            }
        
        # Merge updated results into return value if any files were copied
        if updated_results:
            logger.info(f"Updated changed_files for {len(updated_results)} subtasks via reducer")
        
        # Cleanup worktrees unconditionally after copy attempt
        for wt_id, wt_path in worktrees.items():
            try:
                await cleanup_worktree(wt_path, config.workspace_root)
                logger.info("Cleaned up worktree for subtask %s", wt_id)
            except Exception as e:
                logger.warning("Failed to cleanup worktree %s: %s", wt_path, e)
        messages.append("🧹 Cleaned up all worktrees")
    else:
        messages.append("No worktrees to copy (workers used main workspace)")
    
    # Check if there are more waves to execute BEFORE LLM review
    waves = state.get("waves", [])
    all_subtask_ids_with_results = set(state.get("results", {}).keys()) | set(updated_results.keys())
    has_pending_waves = any(
        sid not in all_subtask_ids_with_results
        for wave in waves
        for sid in wave
    )

    if has_pending_waves:
        messages.append("⏭️ Pending waves remain — skipping validation, proceeding to next wave")

        # Update subtask statuses: mark executed subtasks as DONE
        subtasks = state.get("subtasks", [])
        for subtask in subtasks:
            subtask_id = subtask["id"]
            if subtask_id in state.get("results", {}) or subtask_id in updated_results:
                # This subtask was executed - mark it as DONE
                updated = {
                    **subtask,
                    "status": SubTaskStatus.DONE,
                }
                updated_subtasks.append(updated)
                logger.info("Subtask %d status → DONE (execution complete)", subtask_id)
            else:
                # Not executed yet - keep as is
                updated_subtasks.append(subtask)

        result = {
            "validation_errors": [],
            "retry_count": 0,
            "status": TaskStatus.EXECUTING,
            "messages": messages,
            "subtasks": updated_subtasks,
        }
        if updated_results:
            result["results"] = updated_results
        return result
    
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
        # Code review failure should NOT block the task — treat as approved with warning
        logger.warning(f"LLM code review failed (non-fatal): {e}")
        messages.append(f"⚠️ Code review skipped (parse error): {str(e)[:100]}")
        messages.append("✅ Proceeding without code review")
    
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
        # Increment retry count (no longer uses operator.add reducer)
        new_retry_count = state.get("retry_count", 0) + 1
        will_fail = new_retry_count >= config.worker.max_retries

        # If this is the final failure, cleanup all worktrees
        if will_fail:
            await cleanup_all_worktrees(config.workspace_root)
            messages.append("🧹 Cleaned up all worktrees (task failed)")

        result = {
            "validation_errors": validation_errors,
            "retry_count": new_retry_count,
            "status": TaskStatus.FAILED if will_fail else TaskStatus.EXECUTING,
            "messages": messages,
            "phase_metrics": phase_metrics_dict,
        }
        # Include updated results if any were modified
        if updated_results:
            result["results"] = updated_results
        return result

    messages.append("✅ All validations passed")

    # Mark ALL subtasks as DONE before committing
    subtasks = state.get("subtasks", [])
    final_subtasks = []
    for subtask in subtasks:
        final_subtasks.append({**subtask, "status": SubTaskStatus.DONE})

    result = {
        "validation_errors": [],
        "retry_count": 0,
        "status": TaskStatus.COMMITTING,
        "messages": messages,
        "phase_metrics": phase_metrics_dict,
        "subtasks": final_subtasks,
    }
    # Include updated results if any were modified
    if updated_results:
        result["results"] = updated_results
    return result


async def _llm_code_review(
    task_description: str,
    file_contents: dict[str, str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Call LLM via ChatOpenAI for code review.

    Args:
        task_description: Original task description
        file_contents: Mapping of file paths to their content

    Returns:
        Tuple of (review_result dict, metrics dict)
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
    model_name = config.models.worker_cheap
    logger.info("LLM validation starting with model: %s", model_name)

    llm = create_llm(
        model=model_name,
        temperature=0.3,
        max_tokens=config.validation.max_tokens,
        timeout=config.validation.timeout,
    )

    # Use callback-based tracking (reliable with OpenRouter/Bifrost)
    usage_tracker = UsageTrackingCallback()
    response = await llm.ainvoke(
        [HumanMessage(content=prompt)],
        config={"callbacks": [usage_tracker]},
    )

    # Extract metrics: try callback first, then usage_metadata fallback
    cb_metrics = usage_tracker.get_metrics()

    if cb_metrics["total_tokens"] > 0:
        prompt_tokens = cb_metrics["prompt_tokens"]
        completion_tokens = cb_metrics["completion_tokens"]
        total_tokens = cb_metrics["total_tokens"]
    else:
        usage = getattr(response, "usage_metadata", None)
        if usage:
            prompt_tokens = getattr(usage, "input_tokens", 0)
            completion_tokens = getattr(usage, "output_tokens", 0)
            total_tokens = prompt_tokens + completion_tokens
        else:
            logger.warning("No usage data in validate response (callback and usage_metadata both empty)")
            prompt_tokens = 0
            completion_tokens = 0
            total_tokens = 0

    pricing = get_model_pricing(model_name)
    cost = (prompt_tokens * pricing["input"] + completion_tokens * pricing["output"]) / 1_000_000

    metrics = {
        "total_tokens": total_tokens,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_cost": cost,
        "call_count": max(cb_metrics["call_count"], 1),
        "model_calls": {model_name: 1},
        "model": model_name,
    }
    logger.info(f"Validate metrics: tokens={total_tokens} [{prompt_tokens}+{completion_tokens}], cost=${cost:.4f}")

    content = response.content

    # Parse JSON response
    try:
        # Try to extract JSON from markdown code block (fallback for models
        # that wrap JSON in ```json ... ```)
        # Use non-greedy regex to avoid capturing mismatched braces
        json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
            logger.debug("Extracted JSON from markdown code block: %d chars", len(json_str))
        else:
            json_str = content
            logger.debug("No markdown block found, using full response as JSON: %d chars", len(json_str))

        # Try to parse the extracted JSON
        try:
            review = json.loads(json_str)
        except json.JSONDecodeError as e:
            # If extraction was from markdown block, the issue might be malformed JSON
            # Log more details for debugging
            logger.error(
                "JSON parse error at line %d, column %d: %s",
                e.lineno, e.colno, e.msg
            )
            logger.error("Failed JSON content (first 500 chars): %s...", json_str[:500])

            # Try to salvage by finding valid JSON boundaries
            # Look for the first { and last } that might form valid JSON
            if "{" in json_str and "}" in json_str:
                first_brace = json_str.find("{")
                last_brace = json_str.rfind("}")
                if first_brace < last_brace:
                    logger.info("Attempting to salvage JSON by using boundaries: [%d, %d]", first_brace, last_brace)
                    salvaged_json = json_str[first_brace:last_brace+1]
                    try:
                        review = json.loads(salvaged_json)
                        logger.info("✓ Successfully salvaged JSON from boundaries")
                    except json.JSONDecodeError as e2:
                        logger.error("Salvaged JSON also failed: %s", e2)
                        raise ValueError(f"Invalid JSON in LLM response: {e}")
                else:
                    raise ValueError(f"Invalid JSON in LLM response: {e}")
            else:
                raise ValueError(f"Invalid JSON in LLM response: {e}")

        review_result = {
            "approved": review.get("approved", False),
            "errors": review.get("errors", []),
            "suggestions": review.get("suggestions", []),
        }
        return review_result, metrics
    except ValueError as e:
        logger.error("Failed to parse LLM response: %s", content[:1000])
        raise


def should_retry(state: OrchestratorState) -> Literal["commit", "execute", "retry", "fail"]:
    """Determine next step based on validation results.

    Args:
        state: Current orchestrator state

    Returns:
        'execute' if pending waves remain
        'commit' if no validation errors and all waves completed
        'fail' if max retries exceeded or status is FAILED/CANCELLED
        'retry' otherwise
    """
    # If status is explicitly FAILED or CANCELLED, route to fail immediately
    if state.get("status") == TaskStatus.FAILED:
        logger.info("Status is FAILED — routing to fail")
        return "fail"
    if state.get("status") == TaskStatus.CANCELLED:
        logger.info("Status is CANCELLED — routing to fail")
        return "fail"

    # Check if there are still pending waves to execute
    waves = state.get("waves", [])
    results = state.get("results", {})

    # Find if there's any wave with subtasks that don't have results yet
    # (Not failed retries — those are handled by the retry path below)
    has_pending_waves = False
    for wave in waves:
        for subtask_id in wave:
            if subtask_id not in results:
                has_pending_waves = True
                break
        if has_pending_waves:
            break

    # If there are truly pending waves (never executed), go to next execution wave
    if has_pending_waves:
        logger.info("Pending waves remain — skipping validation, proceeding to next wave")
        return "execute"

    # No pending waves — check validation status
    if len(state["validation_errors"]) == 0:
        return "commit"

    if state["retry_count"] >= config.worker.max_retries:
        return "fail"

    return "retry"
