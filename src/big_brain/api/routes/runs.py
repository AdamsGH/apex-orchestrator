"""APEX API: runs."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from big_brain.api.models import RunResponse, RunSummaryResponse
from big_brain.graph.state import TaskStatus

router = APIRouter(prefix="/runs", tags=["runs"])


@router.get("", response_model=list[RunSummaryResponse])
async def list_runs(request: Request):
    """Get list of all runs with summary information from checkpointer."""
    run_ids = request.app.state.runs.keys()
    summaries = []

    for run_id in run_ids:
        try:
            config = {"configurable": {"thread_id": run_id}}
            snapshot = await request.app.state.graph.aget_state(config)

            if snapshot is None or snapshot.values is None:
                continue

            state = snapshot.values
            results = state.get("results", {})

            # Sum worker costs
            total_cost = sum(r.get("cost", 0) for r in results.values())

            # Add phase_metrics costs (decompose, validate)
            phase_metrics = state.get("phase_metrics", {})
            for phase_name, metrics in phase_metrics.items():
                if isinstance(metrics, dict):
                    total_cost += metrics.get("cost", 0)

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
        except Exception as e:
            # Skip runs that can't be loaded
            continue

    return summaries


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(run_id: str, request: Request):
    """Get detailed information about a specific run from checkpointer."""
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

    try:
        config = {"configurable": {"thread_id": run_id}}
        snapshot = await request.app.state.graph.aget_state(config)

        if snapshot is None or snapshot.values is None:
            raise HTTPException(status_code=404, detail=f"Run state not found for {run_id}")

        state = snapshot.values
        return RunResponse(
            task_description=state["task_description"],
            context=state["context"],
            subtasks=state["subtasks"],
            waves=state["waves"],
            results=state["results"],
            phase_metrics=state.get("phase_metrics", {}),
            validation_errors=state["validation_errors"],
            retry_count=state.get("retry_count", 0),
            status=state["status"],
            messages=state["messages"],
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve run: {str(e)}")
