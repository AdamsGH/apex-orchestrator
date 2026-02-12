"""APEX API: tasks."""
from __future__ import annotations

import asyncio
import logging
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request

from big_brain.api.models import TaskCreate, TaskResponse
from big_brain.graph.state import TaskStatus, create_initial_state

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tasks", tags=["tasks"])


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
    
    # Store in app state
    request.app.state.runs[run_id] = initial_state
    logger.info(f"Created task {run_id}: {task_create.description}")
    
    # Start graph execution in background
    async def run_graph() -> None:
        """Execute graph and update state."""
        try:
            config = {"configurable": {"thread_id": run_id}}
            result = await request.app.state.graph.ainvoke(initial_state, config)
            request.app.state.runs[run_id] = result
            logger.info(f"Task {run_id} completed successfully")
        except Exception as e:
            logger.error(f"Task {run_id} failed: {e}", exc_info=True)
            # Update state with error and FAILED status
            current_state = request.app.state.runs.get(run_id, initial_state)
            current_state["status"] = TaskStatus.FAILED
            current_state["messages"] = current_state.get("messages", []) + [f"Error: {str(e)}"]
            request.app.state.runs[run_id] = current_state
    
    # Create background task
    asyncio.create_task(run_graph())
    
    # Return initial response
    return TaskResponse(
        run_id=run_id,
        task_description=initial_state["task_description"],
        context=initial_state["context"],
        subtasks=initial_state["subtasks"],
        waves=initial_state["waves"],
        results=initial_state["results"],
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
        TaskResponse with current state
        
    Raises:
        HTTPException: If task not found
    """
    if run_id not in request.app.state.runs:
        logger.warning(f"Task {run_id} not found")
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")
    
    state = request.app.state.runs[run_id]
    
    return TaskResponse(
        run_id=run_id,
        task_description=state["task_description"],
        context=state["context"],
        subtasks=state["subtasks"],
        waves=state["waves"],
        results=state["results"],
        validation_errors=state["validation_errors"],
        retry_count=state["retry_count"],
        status=state["status"],
        messages=state["messages"],
    )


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
