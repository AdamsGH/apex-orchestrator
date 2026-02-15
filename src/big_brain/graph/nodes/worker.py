"""APEX Node: worker — execute single subtask via LangChain agent."""

from __future__ import annotations

import logging

from big_brain.graph.state import SubTask, WorkerResult
from big_brain.workers.langchain_agent_worker import run_worker

logger = logging.getLogger(__name__)


async def worker_node(state: dict) -> dict:
    """Execute a single subtask via LangChain react agent.

    Delegates to the LangChain agent worker which manages LLM, tools, and
    execution lifecycle. Returns real cost/token metrics.

    Args:
        state: Dict with 'subtask' key containing SubTask definition.

    Returns:
        Dict with 'results' (mapping subtask_id -> WorkerResult) and 'messages'.
    """
    logger.info("WORKER_NODE ENTERED with state keys: %s", list(state.keys()))
    try:
        subtask: SubTask | None = state.get("subtask")

        if not subtask:
            logger.error("No subtask provided to worker_node")
            return {
                "results": {},
                "messages": ["ERROR: No subtask provided to worker"],
            }

        subtask_id = subtask["id"]
        description = subtask["description"]

        logger.info("Worker node starting subtask %d: %s", subtask_id, description[:60])

        # Add progress message BEFORE starting worker
        start_msg = f"[Subtask {subtask_id}] Starting worker execution: {description[:80]}..."

        # Workspace may be overridden by a worktree path set in execute_node
        workspace_path = subtask.get("worktree_path")

        result: WorkerResult = await run_worker(
            subtask=subtask,
            workspace_path=workspace_path,
        )

        # Worker completed - log_msg will be added below

        # Log message
        if result["success"]:
            log_msg = (
                f"[Subtask {subtask_id}] \u2713 SUCCESS "
                f"({result['duration']:.1f}s, ${result['cost']:.4f}) - "
                f"{description[:50]}..."
            )
        else:
            log_msg = (
                f"[Subtask {subtask_id}] \u2717 FAILED "
                f"({result['duration']:.1f}s) - {description[:50]}...\n"
                f"  Error: {result['error'][:100] if result['error'] else 'unknown'}"
            )

        logger.info(log_msg)

        return {
            "results": {subtask_id: result},
            "messages": [start_msg, log_msg],
        }
    except Exception as e:
        logger.exception("WORKER_NODE FATAL: %s", e)
        raise
