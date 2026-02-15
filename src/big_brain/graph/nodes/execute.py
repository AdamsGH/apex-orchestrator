"""APEX Node: execute — dispatch parallel workers with git isolation."""

from __future__ import annotations

import logging
from typing import Any

from langgraph.types import Send

from big_brain.config import config
from big_brain.graph.state import OrchestratorState, SubTaskStatus, TaskStatus
from big_brain.workers.git_isolation import create_worktree

logger = logging.getLogger(__name__)


async def execute_node(state: OrchestratorState) -> dict[str, Any]:
    """Prepare current wave for execution with git worktree isolation.

    1. Finds the first wave with subtasks that don't have results yet
    2. Creates a git worktree per subtask for parallel isolation
    3. Marks subtasks as RUNNING with worktree_path attached
    4. Returns updated state (dispatch happens via route_after_execute)

    Returns:
        Partial state update with updated subtasks, status, and messages.
    """
    # Check for cancellation first
    if state.get("status") == TaskStatus.CANCELLED:
        logger.info("Execute node: task cancelled, returning early")
        return {"status": TaskStatus.CANCELLED, "messages": ["Task cancelled by user"]}

    waves = state.get("waves", [])
    subtasks = list(state.get("subtasks", []))
    results = state.get("results", {})

    if not waves or not subtasks:
        logger.warning("No waves or subtasks found in state")
        return {
            "status": TaskStatus.VALIDATING,
            "messages": ["No subtasks to execute — skipping to validate"],
        }

    # Find the current wave: first wave with subtasks that need execution
    retry_count = state.get("retry_count", 0)

    # Determine which subtasks need execution:
    # - No result yet (pending)
    # - Result exists but success=False (failed, needs retry)
    def needs_execution(subtask_id: int) -> bool:
        if subtask_id not in results:
            return True
        return not results[subtask_id].get("success", False)

    # Find first wave with subtasks that need execution
    current_wave_idx = None
    for idx, wave in enumerate(waves):
        for subtask_id in wave:
            if needs_execution(subtask_id):
                current_wave_idx = idx
                break
        if current_wave_idx is not None:
            break

    if current_wave_idx is None:
        logger.info("All waves completed")
        return {
            "status": TaskStatus.VALIDATING,
            "messages": ["All waves completed — moving to validation"],
        }

    # Filter to only subtasks that need execution in this wave
    current_wave = [
        subtask_id for subtask_id in waves[current_wave_idx]
        if needs_execution(subtask_id)
    ]
    wave_size = len(current_wave)
    logger.info("Executing wave %d/%d with %d subtasks", current_wave_idx + 1, len(waves), wave_size)

    # Create git worktrees for each subtask in the wave
    workspace = config.workspace_root
    worktree_map: dict[int, str] = {}

    # Always create worktrees for isolation, even for single subtasks
    logger.info("Creating %d worktree(s) for isolated execution", wave_size)
    for subtask_id in current_wave:
        # Skip if this subtask already succeeded (shouldn't be in current_wave, but defensive)
        if subtask_id in results and results[subtask_id].get("success"):
            logger.info("Skipping subtask %d (already succeeded)", subtask_id)
            continue
        try:
            wt_path = await create_worktree(workspace, subtask_id)
            worktree_map[subtask_id] = wt_path
            logger.info("✓ Worktree for subtask %d: %s", subtask_id, wt_path)
        except Exception as e:
            logger.error("✗ Failed to create worktree for subtask %d: %s", subtask_id, e)
            # Fall back to shared workspace for this subtask
            worktree_map[subtask_id] = workspace
            logger.warning("Falling back to shared workspace for subtask %d", subtask_id)

    # Update subtasks in current wave to RUNNING status with worktree path
    # If this is a retry, add validation feedback to help workers fix issues
    validation_errors = state.get("validation_errors", [])

    updated_subtasks = []
    for subtask in subtasks:
        if subtask["id"] in current_wave:
            updated = {
                **subtask,
                "status": SubTaskStatus.RUNNING,
                "worktree_path": worktree_map.get(subtask["id"], workspace),
            }

            # Add validation feedback if this is a retry
            if retry_count > 0 and validation_errors:
                # Filter errors relevant to this subtask's files
                subtask_files = set(subtask.get("files", []))
                relevant_errors = [
                    err for err in validation_errors
                    if any(f in err for f in subtask_files)
                ]
                # If no file-specific errors, include general errors
                if not relevant_errors and validation_errors:
                    relevant_errors = validation_errors[:3]  # Limit to avoid overwhelming

                updated["validation_feedback"] = relevant_errors
                logger.info(
                    "Retry %d for subtask %d with %d validation errors",
                    retry_count, subtask["id"], len(relevant_errors)
                )
            else:
                updated["validation_feedback"] = None

            updated_subtasks.append(updated)
            logger.debug("Subtask %d status → RUNNING (worktree: %s)", subtask["id"], updated["worktree_path"])
        else:
            updated_subtasks.append(subtask)

    # Clear validation errors for this retry attempt
    messages = [f"Wave {current_wave_idx + 1}: dispatching {wave_size} workers (git-isolated)"]
    if retry_count > 0:
        messages.append(f"Retry attempt {retry_count}/{config.worker.max_retries} with validation feedback")

    return {
        "subtasks": updated_subtasks,
        "status": TaskStatus.EXECUTING,
        "validation_errors": [],  # Clear errors for this retry
        "messages": messages,
    }


def route_after_execute(state: OrchestratorState) -> list[Send]:
    """Route function for conditional edges: create Send commands for running subtasks.

    Called by LangGraph after execute_node. Returns a Send for each RUNNING
    subtask, dispatching them to the ``worker`` node in parallel.
    """
    subtasks = state.get("subtasks", [])
    sends = []
    for subtask in subtasks:
        if subtask["status"] == SubTaskStatus.RUNNING:
            sends.append(Send("worker", {"subtask": subtask}))
            logger.info("Dispatching worker for subtask %d", subtask["id"])

    if not sends:
        # No running subtasks — send to validate directly
        logger.warning("No running subtasks found, routing to validate")
        sends.append(Send("validate", state))

    logger.info("route_after_execute: dispatching %d Send commands", len(sends))
    return sends
