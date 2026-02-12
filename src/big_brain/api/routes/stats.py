"""APEX API: stats."""
from __future__ import annotations

from fastapi import APIRouter, Request

from big_brain.api.models import StatsResponse
from big_brain.graph.state import TaskStatus

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("", response_model=StatsResponse)
async def get_stats(request: Request):
    """Get aggregated statistics across all runs."""
    runs: dict = request.app.state.runs
    total = len(runs)
    successful = sum(1 for s in runs.values() if s["status"] == TaskStatus.DONE)
    failed = sum(1 for s in runs.values() if s["status"] == TaskStatus.FAILED)

    total_cost = 0.0
    all_durations: list[float] = []
    for state in runs.values():
        for result in state.get("results", {}).values():
            total_cost += result.get("cost", 0)
            all_durations.append(result.get("duration", 0))

    avg_duration = sum(all_durations) / len(all_durations) if all_durations else 0.0

    return StatsResponse(
        total_runs=total,
        successful=successful,
        failed=failed,
        total_cost=total_cost,
        avg_duration=avg_duration,
    )
