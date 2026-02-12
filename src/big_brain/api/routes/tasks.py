"""APEX API: tasks."""
from __future__ import annotations

import asyncio
import logging
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request

from big_brain.api.models import TaskCreate, TaskResponse, RunSummaryResponse
from big_brain.graph.state import TaskStatus, create_initial_state

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[RunSummaryResponse])
async def list_tasks(request: Request):
    """Get list of all tasks with summary information from checkpointer."""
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
            # Skip tasks that can't be loaded
            continue

    return summaries


@router.post("/", response_model=TaskResponse)
async def create_task(task_create: TaskCreate, request: Request) -> TaskResponse:
    """Create a new task and start orchestration in background.
    
    Args:
        task_create: Task creation request with description
        request: FastAPI request object for accessing app state
        
    Returns:
        TaskResponse with run_id and initial state
        
    Raises:
        HTTPException: If graph is not initialized
    """
    # Validate graph exists
    if not hasattr(request.app.state, "graph") or request.app.state.graph is None:
        logger.error("Graph not initialized in app state")
        raise HTTPException(status_code=500, detail="Orchestrator graph not initialized")
    
    # Create run_id and initial state
    run_id = str(uuid4())
    initial_state = create_initial_state(task_create.description)

    # Track run_id (checkpointer handles state)
    request.app.state.runs[run_id] = True
    logger.info(f"Created task {run_id}: {task_create.description}")

    # Start graph execution in background
    async def run_graph() -> None:
        """Execute graph and update state via checkpointer."""
        logger.info(f"[DEBUG] Starting graph execution for task {run_id}")
        try:
            config = {"configurable": {"thread_id": run_id}}
            logger.info(f"[DEBUG] About to invoke graph for task {run_id}")
            result = await request.app.state.graph.ainvoke(initial_state, config)
            logger.info(f"[DEBUG] Graph ainvoke completed for task {run_id}")
            logger.info(f"Task {run_id} completed successfully with status: {result.get('status')}")
        except Exception as e:
            logger.error(f"Task {run_id} failed: {e}", exc_info=True)

    # Create background task
    logger.info(f"[DEBUG] Creating background task for {run_id}")
    asyncio.create_task(run_graph())
    logger.info(f"[DEBUG] Background task created for {run_id}")
    
    # Return initial response
    return TaskResponse(
        run_id=run_id,
        task_description=initial_state["task_description"],
        context=initial_state["context"],
        subtasks=initial_state["subtasks"],
        waves=initial_state["waves"],
        results=initial_state["results"],
        phase_metrics=initial_state["phase_metrics"],
        validation_errors=initial_state["validation_errors"],
        retry_count=initial_state["retry_count"],
        status=initial_state["status"],
        messages=initial_state["messages"],
    )


@router.get("/{run_id}", response_model=TaskResponse)
async def get_task_status(run_id: str, request: Request) -> TaskResponse:
    """Get current status of a task.

    Args:
        run_id: Unique task run identifier
        request: FastAPI request object for accessing app state

    Returns:
        TaskResponse with current state from checkpointer

    Raises:
        HTTPException: If task not found
    """
    # Check if task exists in tracked runs
    if run_id not in request.app.state.runs:
        logger.warning(f"Task {run_id} not found in tracked runs")
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")

    # Get current state from checkpointer
    try:
        config = {"configurable": {"thread_id": run_id}}
        snapshot = await request.app.state.graph.aget_state(config)

        if snapshot is None or snapshot.values is None:
            logger.warning(f"No state found in checkpointer for task {run_id}")
            raise HTTPException(status_code=404, detail=f"Task state not found for {run_id}")

        state = snapshot.values

        return TaskResponse(
            run_id=run_id,
            task_description=state["task_description"],
            context=state["context"],
            subtasks=state["subtasks"],
            waves=state["waves"],
            results=state["results"],
            phase_metrics=state["phase_metrics"],
            validation_errors=state["validation_errors"],
            retry_count=state["retry_count"],
            status=state["status"],
            messages=state["messages"],
        )
    except Exception as e:
        logger.error(f"Failed to get state for task {run_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to retrieve task state: {str(e)}")


@router.delete("/{run_id}")
async def cancel_task(run_id: str, request: Request) -> dict:
    """Cancel a task (future: implement cancellation token).
    
    Args:
        run_id: Unique task run identifier
        request: FastAPI request object for accessing app state
        
    Returns:
        Confirmation message
        
    Raises:
        HTTPException: If task not found
    """
    if run_id not in request.app.state.runs:
        logger.warning(f"Task {run_id} not found for cancellation")
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")
    
    logger.info(f"Cancellation requested for task {run_id}")
    # TODO: Implement cancellation token support
    
    return {"message": f"Cancellation requested for task {run_id}"}
