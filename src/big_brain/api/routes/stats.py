"""APEX API: stats."""
from __future__ import annotations

from fastapi import APIRouter, Request

from big_brain.api.models import StatsResponse
from big_brain.graph.state import TaskStatus

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("", response_model=StatsResponse)
async def get_stats(request: Request):
    """Retrieve aggregated statistics for all orchestration runs.
    
    This endpoint collects and aggregates metrics across all runs stored in the checkpointer,
    including success/failure rates, total costs, and average execution durations.
    
    Args:
        request: FastAPI Request object containing application state with:
            - app.state.runs: Dictionary of run IDs
            - app.state.graph: LangGraph instance for accessing run states
    
    Returns:
        StatsResponse: Aggregated statistics containing:
            - total_runs: Total number of runs processed
            - successful: Count of runs with TaskStatus.DONE
            - failed: Count of runs with TaskStatus.FAILED
            - total_cost: Sum of all execution costs (from phase_metrics + WorkerResult.cost)
            - avg_duration: Average execution duration across all runs (seconds)

    Notes:
        - Skips runs that cannot be loaded (e.g., corrupted state)
        - Only includes runs with valid state snapshots
        - Averages are calculated only from runs with duration data
        - Costs are summed from all WorkerResult.cost values AND phase_metrics (decompose, validate)
    
    Example:
        {
            "total_runs": 42,
            "successful": 35,
            "failed": 7,
            "total_cost": 12.45,
            "avg_duration": 23.7
        }
    """
    run_ids = request.app.state.runs.keys()
    total = 0
    successful = 0
    failed = 0
    total_cost = 0.0
    all_durations: list[float] = []

    for run_id in run_ids:
        try:
            config = {"configurable": {"thread_id": run_id}}
            snapshot = await request.app.state.graph.aget_state(config)

            if snapshot is None or snapshot.values is None:
                continue

            state = snapshot.values
            total += 1

            if state["status"] == TaskStatus.DONE:
                successful += 1
            elif state["status"] == TaskStatus.FAILED:
                failed += 1

            # Sum worker costs and durations
            for result in state.get("results", {}).values():
                total_cost += result.get("cost", 0)
                all_durations.append(result.get("duration", 0))

            # Sum phase_metrics costs (decompose, validate)
            phase_metrics = state.get("phase_metrics", {})
            for phase_name, metrics in phase_metrics.items():
                if isinstance(metrics, dict):
                    total_cost += metrics.get("cost", 0)
        except Exception:
            # Skip runs that can't be loaded
            continue

    avg_duration = sum(all_durations) / len(all_durations) if all_durations else 0.0

    return StatsResponse(
        total_runs=total,
        successful=successful,
        failed=failed,
        total_cost=total_cost,
        avg_duration=avg_duration,
    )
