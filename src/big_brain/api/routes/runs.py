"""APEX API: runs."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from big_brain.api.models import RunResponse, RunSummaryResponse
from big_brain.graph.state import TaskStatus

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("", response_model=list[RunSummaryResponse])
async def list_runs(request: Request):
    """Get list of all runs with summary information."""
    runs: dict = request.app.state.runs
    summaries = []
    for run_id, state in runs.items():
        results = state.get("results", {})
        total_cost = sum(r.get("cost", 0) for r in results.values())
        durations = [r.get("duration", 0) for r in results.values()]
        avg_duration = sum(durations) / len(durations) if durations else 0.0
        summaries.append(RunSummaryResponse(
            run_id=run_id,
            task_description=state["task_description"],
            status=state["status"],
            retry_count=state.get("retry_count", 0),
            total_subtasks=len(state.get("subtasks", [])),
            successful_subtasks=sum(1 for r in results.values() if r.get("success")),
            total_cost=total_cost,
            avg_duration=avg_duration,
        ))
    return summaries


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(run_id: str, request: Request):
    """Get detailed information about a specific run."""
    runs: dict = request.app.state.runs
    if run_id not in runs:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

    state = runs[run_id]
    return RunResponse(
        task_description=state["task_description"],
        context=state["context"],
        subtasks=state["subtasks"],
        waves=state["waves"],
        results=state["results"],
        validation_errors=state["validation_errors"],
        retry_count=state.get("retry_count", 0),
        status=state["status"],
        messages=state["messages"],
    )
