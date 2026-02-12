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

    1. Finds the first wave with pending subtasks
    2. Creates a git worktree per subtask for parallel isolation
    3. Marks subtasks as RUNNING with worktree_path attached
    4. Returns updated state (dispatch happens via route_after_execute)

    Returns:
        Partial state update with updated subtasks, status, and messages.
    """
    waves = state.get("waves", [])
    subtasks = list(state.get("subtasks", []))

    if not waves or not subtasks:
        logger.warning("No waves or subtasks found in state")
        return {
            "status": TaskStatus.VALIDATING,
            "messages": ["No subtasks to execute — skipping to validate"],
        }

    # Find the current wave: first wave with at least one pending subtask
    current_wave_idx = None
    for idx, wave in enumerate(waves):
        for subtask_id in wave:
            subtask = next((st for st in subtasks if st["id"] == subtask_id), None)
            if subtask and subtask["status"] == SubTaskStatus.PENDING:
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

    current_wave = waves[current_wave_idx]
    wave_size = len(current_wave)
    logger.info("Executing wave %d/%d with %d subtasks", current_wave_idx + 1, len(waves), wave_size)

    # Create git worktrees for each subtask in the wave
    workspace = config.workspace_root
    worktree_map: dict[int, str] = {}

    if wave_size > 1:
        # Multiple subtasks → each gets its own worktree
        for subtask_id in current_wave:
            try:
                wt_path = await create_worktree(workspace, subtask_id)
                worktree_map[subtask_id] = wt_path
                logger.debug("Worktree for subtask %d: %s", subtask_id, wt_path)
            except Exception as e:
                logger.error("Failed to create worktree for subtask %d: %s", subtask_id, e)
                # Fall back to shared workspace for this subtask
                worktree_map[subtask_id] = workspace
    else:
        # Single subtask → no isolation needed, use main workspace
        worktree_map[current_wave[0]] = workspace

    # Update subtasks in current wave to RUNNING status with worktree path
    updated_subtasks = []
    for subtask in subtasks:
        if subtask["id"] in current_wave:
            updated = {
                **subtask,
                "status": SubTaskStatus.RUNNING,
                "worktree_path": worktree_map.get(subtask["id"], workspace),
            }
            updated_subtasks.append(updated)
            logger.debug("Subtask %d status → RUNNING (worktree: %s)", subtask["id"], updated["worktree_path"])
        else:
            updated_subtasks.append(subtask)

    return {
        "subtasks": updated_subtasks,
        "status": TaskStatus.EXECUTING,
        "messages": [f"Wave {current_wave_idx + 1}: dispatching {wave_size} workers (git-isolated)"],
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
            logger.debug("Dispatching worker for subtask %d", subtask["id"])

    if not sends:
        # No running subtasks — send to validate directly
        sends.append(Send("validate", state))

    return sends
