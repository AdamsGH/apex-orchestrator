"""APEX API: tasks."""
from __future__ import annotations

import asyncio
import logging
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request

from big_brain.api.models import (
    TaskCreate,
    TaskResponse,
    RunSummaryResponse,
    SubTaskUpdateRequest,
    SubTaskCreateRequest,
    WavesUpdateRequest,
    ReviewDecisionRequest,
    SubTaskResponse,
    SuggestionRequest,
    SuggestionsResponse,
    SuggestionType,
)
from big_brain.graph.state import TaskStatus, SubTaskStatus, SubTask, create_initial_state
from big_brain.graph.validation import (
    validate_dependency_graph,
    validate_wave_ordering,
    validate_file_paths,
)
from big_brain.workers.git_isolation import cleanup_all_worktrees

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[RunSummaryResponse])
async def list_tasks(request: Request, status: Optional[str] = None):
    """Get list of all tasks with summary information from checkpointer.

    Args:
        request: FastAPI request
        status: Optional status filter - 'in_progress', 'completed', 'failed', or 'all'
    """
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

            # Extract created_at from checkpoint metadata or use current time as fallback
            created_at = ""
            try:
                # Checkpoint ID format: "1asdf-..." contains timestamp info
                # Use snapshot metadata or current timestamp
                if hasattr(snapshot, 'metadata') and snapshot.metadata:
                    # LangGraph checkpoints have metadata with timestamp
                    created_at = snapshot.metadata.get('created_at', '')

                if not created_at:
                    # Fallback: use current timestamp (not ideal but prevents errors)
                    from datetime import datetime
                    created_at = datetime.utcnow().isoformat() + 'Z'
            except Exception:
                from datetime import datetime
                created_at = datetime.utcnow().isoformat() + 'Z'

            summaries.append(RunSummaryResponse(
                run_id=run_id,
                task_description=state["task_description"],
                status=state["status"],
                retry_count=state.get("retry_count", 0),
                total_subtasks=len(state.get("subtasks", [])),
                successful_subtasks=sum(1 for r in results.values() if r.get("success")),
                total_cost=total_cost,
                avg_duration=avg_duration,
                created_at=created_at,
            ))
        except Exception as e:
            # Skip tasks that can't be loaded
            continue

    # Filter by status group if requested
    if status and status != "all":
        status_groups = {
            "in_progress": [
                TaskStatus.ANALYZING,
                TaskStatus.DECOMPOSING,
                TaskStatus.EXECUTING,
                TaskStatus.VALIDATING,
                TaskStatus.COMMITTING,
                TaskStatus.REVIEWING,
            ],
            "completed": [TaskStatus.DONE],
            "failed": [TaskStatus.FAILED, TaskStatus.CANCELLED],
        }

        if status in status_groups:
            target_statuses = status_groups[status]
            summaries = [s for s in summaries if s.status in target_statuses]

    # Sort by created_at descending (newest first)
    summaries.sort(key=lambda x: x.created_at, reverse=True)

    return summaries


@router.post("", response_model=TaskResponse)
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

    # Determine review mode: task override > global config
    from big_brain.config import config
    require_review = task_create.require_review if task_create.require_review is not None else config.enable_review_mode

    initial_state = create_initial_state(task_create.description, require_review=require_review)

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
        except asyncio.CancelledError:
            logger.warning(f"Task {run_id} was cancelled")
            # Update state to CANCELLED in checkpointer
            try:
                config = {"configurable": {"thread_id": run_id}}
                snapshot = await request.app.state.graph.aget_state(config)
                if snapshot and snapshot.values:
                    state = snapshot.values.copy()
                    state["status"] = TaskStatus.CANCELLED
                    state["messages"].append(f"Task cancelled by user")
                    await request.app.state.graph.aupdate_state(config, state)
            except Exception as e:
                logger.error(f"Failed to update cancelled state for {run_id}: {e}")
            raise
        except Exception as e:
            logger.error(f"Task {run_id} failed: {e}", exc_info=True)
        finally:
            # Clean up task reference only if in final state
            # REVIEWING is not final - user needs to approve/reject
            try:
                config = {"configurable": {"thread_id": run_id}}
                snapshot = await request.app.state.graph.aget_state(config)
                final_status = snapshot.values.get("status") if snapshot and snapshot.values else None

                # Only cleanup if truly finished (not REVIEWING)
                if final_status and final_status != TaskStatus.REVIEWING:
                    if run_id in request.app.state.tasks:
                        del request.app.state.tasks[run_id]
                    # Keep in runs so task remains accessible
                    logger.info(f"Task {run_id} completed with status {final_status}, cleaned up async task")
                else:
                    # In REVIEWING - keep both for editing
                    if run_id in request.app.state.tasks:
                        del request.app.state.tasks[run_id]
                    logger.info(f"Task {run_id} is in {final_status} state, keeping in runs for review/edit")
            except Exception as e:
                logger.error(f"Failed to check final status for {run_id}: {e}")

    # Create background task and track it
    logger.info(f"[DEBUG] Creating background task for {run_id}")
    task = asyncio.create_task(run_graph())

    # Track both the task and a simple marker
    if not hasattr(request.app.state, "tasks"):
        request.app.state.tasks = {}
    request.app.state.tasks[run_id] = task
    request.app.state.runs[run_id] = True

    logger.info(f"[DEBUG] Background task created for {run_id}")
    logger.info(f"Created task {run_id}: {task_create.description}")
    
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


@router.patch("/{run_id}")
async def update_task_status(run_id: str, request: Request) -> dict:
    """Update task status (e.g., cancel a task).

    Args:
        run_id: Unique task run identifier
        request: FastAPI request object for accessing app state

    Returns:
        Confirmation message with updated status

    Raises:
        HTTPException: If task not found or invalid status
    """
    if run_id not in request.app.state.runs:
        logger.warning(f"Task {run_id} not found for status update")
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")

    # Parse request body
    body = await request.json()
    new_status = body.get("status")

    if not new_status:
        raise HTTPException(status_code=400, detail="Missing 'status' field in request body")

    # Validate status value
    if new_status == "canceled":
        # Check if task is still running (in tasks dict)
        if hasattr(request.app.state, "tasks") and run_id in request.app.state.tasks:
            task = request.app.state.tasks[run_id]
            if not task.done():
                # Cancel the running task
                task.cancel()
                logger.info(f"Cancelled running task {run_id}")
                # Clean up task reference
                del request.app.state.tasks[run_id]

        # Cleanup any stale worktrees
        try:
            from big_brain.config import config
            await cleanup_all_worktrees(config.workspace_root)
        except Exception as e:
            logger.warning(f"Failed to cleanup worktrees on task cancellation: {e}")

        # Update state to CANCELLED in checkpointer
        try:
            config = {"configurable": {"thread_id": run_id}}
            snapshot = await request.app.state.graph.aget_state(config)
            if snapshot and snapshot.values:
                state = snapshot.values.copy()
                state["status"] = TaskStatus.CANCELLED
                state["messages"] = state.get("messages", []) + [f"Task cancelled by user"]
                await request.app.state.graph.aupdate_state(config, state)
                logger.info(f"Updated task {run_id} status to CANCELLED")
        except Exception as e:
            logger.error(f"Failed to update cancelled state for {run_id}: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to update task status: {str(e)}")

        return {
            "message": f"Task {run_id} cancelled successfully",
            "run_id": run_id,
            "status": "canceled"
        }
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported status value: {new_status}")


@router.delete("/{run_id}")
async def cancel_task(run_id: str, request: Request) -> dict:
    """Cancel a running task by cancelling its asyncio.Task.

    Args:
        run_id: Unique task run identifier
        request: FastAPI request object for accessing app state

    Returns:
        Confirmation message with cancellation status

    Raises:
        HTTPException: If task not found or already completed
    """
    if run_id not in request.app.state.runs:
        logger.warning(f"Task {run_id} not found for cancellation")
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")

    # Check if task is still running (in tasks dict)
    if not hasattr(request.app.state, "tasks") or run_id not in request.app.state.tasks:
        logger.info(f"Task {run_id} is not in running tasks, but exists in runs - already completed or in review")
        # Task is already completed or in review state - just remove from runs
        del request.app.state.runs[run_id]
        return {
            "message": f"Task {run_id} removed from tracking",
            "run_id": run_id,
            "status": "removed"
        }

    # Get the asyncio.Task and cancel it
    task = request.app.state.tasks[run_id]

    if task.done():
        logger.info(f"Task {run_id} already completed, removing from tracking")
        # Clean up references
        del request.app.state.tasks[run_id]
        del request.app.state.runs[run_id]
        return {
            "message": f"Task {run_id} already completed, removed from tracking",
            "run_id": run_id,
            "status": "completed"
        }

    # Cancel the task
    task.cancel()
    logger.info(f"Cancelled task {run_id}")

    # Cleanup any stale worktrees
    try:
        from big_brain.config import config
        await cleanup_all_worktrees(config.workspace_root)
    except Exception as e:
        logger.warning(f"Failed to cleanup worktrees on task cancellation: {e}")

    # Clean up references
    del request.app.state.tasks[run_id]
    del request.app.state.runs[run_id]

    return {
        "message": f"Task {run_id} cancelled successfully",
        "run_id": run_id,
        "status": "cancelled"
    }


# Review/Edit Endpoints

@router.put("/{run_id}/subtasks/{subtask_id}", response_model=SubTaskResponse)
async def update_subtask(
    run_id: str,
    subtask_id: int,
    updates: SubTaskUpdateRequest,
    request: Request,
) -> SubTaskResponse:
    """Update a single subtask's properties during review phase.

    Args:
        run_id: Unique task run identifier
        subtask_id: ID of subtask to update
        updates: Fields to update (only non-None fields will be updated)
        request: FastAPI request object

    Returns:
        Updated subtask

    Raises:
        HTTPException: If task not found, not in REVIEWING status, or validation fails
    """
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")

    # Get current state
    config = {"configurable": {"thread_id": run_id}}
    snapshot = await request.app.state.graph.aget_state(config)

    if snapshot is None or snapshot.values is None:
        raise HTTPException(status_code=404, detail=f"Task state not found for {run_id}")

    state = snapshot.values

    # Validate status
    if state["status"] != TaskStatus.REVIEWING:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot edit subtask: task is {state['status']}, must be {TaskStatus.REVIEWING}"
        )

    # Find subtask
    subtasks = state["subtasks"]
    subtask_idx = next((i for i, st in enumerate(subtasks) if st["id"] == subtask_id), None)

    if subtask_idx is None:
        raise HTTPException(
            status_code=404,
            detail=f"Subtask {subtask_id} not found in task {run_id}"
        )

    # Apply updates (only non-None fields)
    updated_subtask = subtasks[subtask_idx].copy()
    update_dict = updates.model_dump(exclude_none=True)

    for key, value in update_dict.items():
        updated_subtask[key] = value

    # Validate file paths if files were updated
    if "files" in update_dict:
        from pathlib import Path
        from big_brain.config import config
        workspace = Path(config.workspace_root)
        is_valid, errors = validate_file_paths(updated_subtask["files"], workspace)
        if not is_valid:
            raise HTTPException(status_code=400, detail=f"Invalid file paths: {'; '.join(errors)}")

    # Update subtasks list
    new_subtasks = subtasks.copy()
    new_subtasks[subtask_idx] = updated_subtask

    # Validate dependency graph
    is_valid, errors = validate_dependency_graph(new_subtasks)
    if not is_valid:
        raise HTTPException(
            status_code=400,
            detail=f"Dependency validation failed: {'; '.join(errors)}"
        )

    # Update state (partial update to avoid quadratic messages growth)
    state_update = {
        "subtasks": new_subtasks,
        "messages": [f"User updated subtask {subtask_id}"]
    }

    await request.app.state.graph.aupdate_state(config, state_update)

    logger.info(f"Updated subtask {subtask_id} in task {run_id}")

    # Return updated subtask
    subtask_dict = {k: v for k, v in updated_subtask.items() if k != "validation_feedback"}
    logger.info(f"[DEBUG] Updated subtask dict for response: {subtask_dict}")
    logger.info(f"[DEBUG] Result type: {type(subtask_dict.get('result'))}, value: {subtask_dict.get('result')}")
    
    try:
        response = SubTaskResponse(**subtask_dict)
        logger.info(f"[DEBUG] SubTaskResponse created successfully for update")
        return response
    except Exception as e:
        logger.error(f"[DEBUG] Failed to create SubTaskResponse for update: {e}", exc_info=True)
        raise


@router.post("/{run_id}/subtasks", response_model=SubTaskResponse)
async def create_subtask(
    run_id: str,
    new_subtask: SubTaskCreateRequest,
    request: Request,
) -> SubTaskResponse:
    """Create a new subtask during review phase.

    Args:
        run_id: Unique task run identifier
        new_subtask: Subtask data
        request: FastAPI request object

    Returns:
        Created subtask with assigned ID

    Raises:
        HTTPException: If task not found, not in REVIEWING status, or validation fails
    """
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")

    # Get current state
    config = {"configurable": {"thread_id": run_id}}
    snapshot = await request.app.state.graph.aget_state(config)

    if snapshot is None or snapshot.values is None:
        raise HTTPException(status_code=404, detail=f"Task state not found for {run_id}")

    state = snapshot.values

    # Validate status
    if state["status"] != TaskStatus.REVIEWING:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot create subtask: task is {state['status']}, must be {TaskStatus.REVIEWING}"
        )

    subtasks = state["subtasks"]

    # Validate limit
    if len(subtasks) >= 200:
        raise HTTPException(
            status_code=400,
            detail="Cannot create more than 200 subtasks"
        )

    # Assign next ID
    next_id = max((st["id"] for st in subtasks), default=0) + 1

    # Validate file paths
    from pathlib import Path
    from big_brain.config import config
    workspace = Path(config.workspace_root)
    is_valid, errors = validate_file_paths(new_subtask.files, workspace)
    if not is_valid:
        raise HTTPException(status_code=400, detail=f"Invalid file paths: {'; '.join(errors)}")

    # Create subtask
    created_subtask: SubTask = {
        "id": next_id,
        "description": new_subtask.description,
        "files": new_subtask.files,
        "read_files": new_subtask.read_files,
        "depends_on": new_subtask.depends_on,
        "model": new_subtask.model,
        "status": SubTaskStatus.PENDING,
        "result": None,
        "validation_feedback": None,
    }

    # Add to subtasks
    new_subtasks = subtasks + [created_subtask]

    # Validate dependency graph
    is_valid, errors = validate_dependency_graph(new_subtasks)
    if not is_valid:
        raise HTTPException(
            status_code=400,
            detail=f"Dependency validation failed: {'; '.join(errors)}"
        )

    # Recalculate waves (add to appropriate wave based on dependencies)
    waves = state["waves"]
    new_waves = _recalculate_waves_for_new_subtask(waves, created_subtask, new_subtasks)

    # Validate wave structure after recalculation
    is_valid, errors = validate_wave_ordering(new_waves, new_subtasks)
    if not is_valid:
        logger.error(f"Wave validation failed after creating subtask {next_id}: {errors}")
        raise HTTPException(
            status_code=400,
            detail=f"Wave validation failed: {'; '.join(errors)}"
        )

    # Update state (partial update to avoid quadratic messages growth)
    state_update = {
        "subtasks": new_subtasks,
        "waves": new_waves,
        "messages": [f"User created subtask {next_id}"]
    }

    await request.app.state.graph.aupdate_state(config, state_update)

    logger.info(f"Created subtask {next_id} in task {run_id}")
    
    # Debug: Log the subtask data before validation
    subtask_dict = {k: v for k, v in created_subtask.items() if k != "validation_feedback"}
    logger.info(f"[DEBUG] Subtask dict for response: {subtask_dict}")
    logger.info(f"[DEBUG] Result type: {type(subtask_dict.get('result'))}, value: {subtask_dict.get('result')}")
    
    try:
        response = SubTaskResponse(**subtask_dict)
        logger.info(f"[DEBUG] SubTaskResponse created successfully")
        return response
    except Exception as e:
        logger.error(f"[DEBUG] Failed to create SubTaskResponse: {e}", exc_info=True)
        raise


@router.delete("/{run_id}/subtasks/{subtask_id}")
async def delete_subtask(
    run_id: str,
    subtask_id: int,
    request: Request,
) -> dict:
    """Delete a subtask during review phase.

    Args:
        run_id: Unique task run identifier
        subtask_id: ID of subtask to delete
        request: FastAPI request object

    Returns:
        Confirmation message

    Raises:
        HTTPException: If task not found, not in REVIEWING status, or subtask has dependents
    """
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")

    # Get current state
    config = {"configurable": {"thread_id": run_id}}
    snapshot = await request.app.state.graph.aget_state(config)

    if snapshot is None or snapshot.values is None:
        raise HTTPException(status_code=404, detail=f"Task state not found for {run_id}")

    state = snapshot.values

    # Validate status
    if state["status"] != TaskStatus.REVIEWING:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete subtask: task is {state['status']}, must be {TaskStatus.REVIEWING}"
        )

    subtasks = state["subtasks"]

    # Find subtask
    subtask_idx = next((i for i, st in enumerate(subtasks) if st["id"] == subtask_id), None)

    if subtask_idx is None:
        raise HTTPException(
            status_code=404,
            detail=f"Subtask {subtask_id} not found in task {run_id}"
        )

    # Check for dependents
    dependents = [st["id"] for st in subtasks if subtask_id in st["depends_on"]]

    if dependents:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot delete subtask {subtask_id}: {len(dependents)} subtask(s) depend on it: {dependents}"
        )

    # Remove subtask
    new_subtasks = [st for st in subtasks if st["id"] != subtask_id]

    # Recalculate waves (remove from waves)
    waves = state["waves"]
    new_waves = [[st_id for st_id in wave if st_id != subtask_id] for wave in waves]
    # Remove empty waves
    new_waves = [wave for wave in new_waves if wave]

    # Update state (partial update to avoid quadratic messages growth)
    state_update = {
        "subtasks": new_subtasks,
        "waves": new_waves,
        "messages": [f"User deleted subtask {subtask_id}"]
    }

    await request.app.state.graph.aupdate_state(config, state_update)

    logger.info(f"Deleted subtask {subtask_id} from task {run_id}")

    return {
        "message": f"Subtask {subtask_id} deleted successfully",
        "run_id": run_id,
        "subtask_id": subtask_id
    }


@router.put("/{run_id}/waves", response_model=TaskResponse)
async def update_waves(
    run_id: str,
    waves_update: WavesUpdateRequest,
    request: Request,
) -> TaskResponse:
    """Reorganize subtasks into different waves during review phase.

    Args:
        run_id: Unique task run identifier
        waves_update: New wave structure
        request: FastAPI request object

    Returns:
        Updated task response

    Raises:
        HTTPException: If task not found, not in REVIEWING status, or validation fails
    """
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")

    # Get current state
    config = {"configurable": {"thread_id": run_id}}
    snapshot = await request.app.state.graph.aget_state(config)

    if snapshot is None or snapshot.values is None:
        raise HTTPException(status_code=404, detail=f"Task state not found for {run_id}")

    state = snapshot.values

    # Validate status
    if state["status"] != TaskStatus.REVIEWING:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot update waves: task is {state['status']}, must be {TaskStatus.REVIEWING}"
        )

    subtasks = state["subtasks"]
    new_waves = waves_update.waves

    # Validate wave structure
    is_valid, errors = validate_wave_ordering(new_waves, subtasks)
    if not is_valid:
        raise HTTPException(
            status_code=400,
            detail=f"Wave validation failed: {'; '.join(errors)}"
        )

    # Update state (partial update to avoid quadratic messages growth)
    state_update = {
        "waves": new_waves,
        "messages": [f"User reorganized waves ({len(new_waves)} waves)"]
    }

    await request.app.state.graph.aupdate_state(config, state_update)

    logger.info(f"Updated waves for task {run_id}: {len(new_waves)} waves")

    return TaskResponse(
        run_id=run_id,
        task_description=state_update["task_description"],
        context=state_update["context"],
        subtasks=state_update["subtasks"],
        waves=state_update["waves"],
        results=state_update["results"],
        phase_metrics=state_update["phase_metrics"],
        validation_errors=state_update["validation_errors"],
        retry_count=state_update["retry_count"],
        status=state_update["status"],
        messages=state_update["messages"],
    )


@router.post("/{run_id}/approve", response_model=TaskResponse)
async def approve_plan(
    run_id: str,
    decision: ReviewDecisionRequest,
    request: Request,
) -> TaskResponse:
    """Approve or reject decomposition plan and continue/stop execution.

    If approved=True:
        - Transitions status: REVIEWING → EXECUTING
        - Resumes graph execution (calls graph.ainvoke)

    If approved=False:
        - Transitions status: REVIEWING → FAILED
        - Logs rejection reason

    Args:
        run_id: Unique task run identifier
        decision: Approval decision
        request: FastAPI request object

    Returns:
        Updated task response

    Raises:
        HTTPException: If task not found or not in REVIEWING status
    """
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")

    # Get current state
    config = {"configurable": {"thread_id": run_id}}
    snapshot = await request.app.state.graph.aget_state(config)

    if snapshot is None or snapshot.values is None:
        raise HTTPException(status_code=404, detail=f"Task state not found for {run_id}")

    state = snapshot.values

    # Validate status
    if state["status"] != TaskStatus.REVIEWING:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot approve/reject: task is {state['status']}, must be {TaskStatus.REVIEWING}"
        )

    if decision.approved:
        # Approve and continue execution
        state_update = state.copy()
        state_update["status"] = TaskStatus.EXECUTING
        state_update["messages"].append(
            f"✅ User approved decomposition plan. {decision.reason or 'No notes provided.'}"
        )

        await request.app.state.graph.aupdate_state(config, state_update)

        logger.info(f"Plan approved for task {run_id}, resuming execution")
        logger.info(f"[DEBUG] Current state before resume: status={state_update.get('status')}, validation_errors={state_update.get('validation_errors')}")

        # Resume graph execution from current state
        # Graph will continue from execute node
        try:
            # Use astream to continue from current state
            logger.info(f"[DEBUG] Resuming graph with astream for task {run_id}")
            async for event in request.app.state.graph.astream(None, config):
                logger.debug(f"[DEBUG] Graph event: {event}")
            
            # Get final state after resume
            final_snapshot = await request.app.state.graph.aget_state(config)
            result = final_snapshot.values if final_snapshot else {}
            logger.info(f"Graph resumed for task {run_id}, final status: {result.get('status')}")

            # Get final state after resume
            final_snapshot = await request.app.state.graph.aget_state(config)
            final_state = final_snapshot.values

            return TaskResponse(
                run_id=run_id,
                task_description=final_state["task_description"],
                context=final_state["context"],
                subtasks=final_state["subtasks"],
                waves=final_state["waves"],
                results=final_state["results"],
                phase_metrics=final_state["phase_metrics"],
                validation_errors=final_state["validation_errors"],
                retry_count=final_state["retry_count"],
                status=final_state["status"],
                messages=final_state["messages"],
            )
        except Exception as e:
            logger.error(f"Failed to resume graph for task {run_id}: {e}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to resume execution: {str(e)}"
            )

    else:
        # Reject and mark as failed
        state_update = state.copy()
        state_update["status"] = TaskStatus.FAILED
        state_update["messages"].append(
            f"❌ User rejected decomposition plan. Reason: {decision.reason or 'No reason provided'}"
        )

        await request.app.state.graph.aupdate_state(config, state_update)

        logger.info(f"Plan rejected for task {run_id}: {decision.reason}")

        return TaskResponse(
            run_id=run_id,
            task_description=state_update["task_description"],
            context=state_update["context"],
            subtasks=state_update["subtasks"],
            waves=state_update["waves"],
            results=state_update["results"],
            phase_metrics=state_update["phase_metrics"],
            validation_errors=state_update["validation_errors"],
            retry_count=state_update["retry_count"],
            status=state_update["status"],
            messages=state_update["messages"],
        )


@router.post("/{run_id}/suggestions", response_model=SuggestionsResponse)
async def get_suggestions(
    run_id: str,
    request_body: SuggestionRequest,
    request: Request,
) -> SuggestionsResponse:
    """Generate AI suggestions for plan optimization.
    
    Args:
        run_id: Unique task run identifier
        request_body: Suggestion request with types to generate
        request: FastAPI request object
        
    Returns:
        SuggestionsResponse with suggestions and parallelism scores
        
    Raises:
        HTTPException: If task not found or not in REVIEWING status
    """
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")
    
    # Get current state
    config = {"configurable": {"thread_id": run_id}}
    snapshot = await request.app.state.graph.aget_state(config)
    
    if snapshot is None or snapshot.values is None:
        raise HTTPException(status_code=404, detail=f"Task state not found for {run_id}")
    
    state = snapshot.values
    
    # Validate status
    if state["status"] != TaskStatus.REVIEWING:
        raise HTTPException(
            status_code=400,
            detail=f"Suggestions only available in REVIEWING status, current: {state['status']}"
        )
    
    subtasks = state["subtasks"]
    waves = state["waves"]
    
    # Import suggestion generators
    from big_brain.api.routes.suggestions import (
        generate_fix_deps_suggestion,
        generate_optimize_waves_suggestion,
        generate_split_subtask_suggestion,
        generate_merge_subtasks_suggestion,
        calculate_parallelism_score,
    )
    
    # Generate suggestions based on requested types
    all_suggestions = []
    
    for suggestion_type in request_body.types:
        try:
            if suggestion_type == SuggestionType.FIX_DEPS:
                suggestion = await generate_fix_deps_suggestion(subtasks, waves)
                if suggestion:
                    all_suggestions.append(suggestion)
            
            elif suggestion_type == SuggestionType.OPTIMIZE_WAVES:
                suggestion = await generate_optimize_waves_suggestion(subtasks, waves)
                if suggestion:
                    all_suggestions.append(suggestion)
            
            elif suggestion_type == SuggestionType.SPLIT_SUBTASK:
                suggestions = await generate_split_subtask_suggestion(subtasks)
                all_suggestions.extend(suggestions)
            
            elif suggestion_type == SuggestionType.MERGE_SUBTASKS:
                suggestions = await generate_merge_subtasks_suggestion(subtasks)
                all_suggestions.extend(suggestions)
        
        except Exception as e:
            logger.error(f"Error generating {suggestion_type} suggestion: {e}", exc_info=True)
            # Continue with other suggestion types
            continue
    
    # Calculate current parallelism score
    current_score = calculate_parallelism_score(subtasks, waves)
    
    # Calculate optimized score (simulate applying all suggestions)
    # For simplicity, use the best individual suggestion's improvement
    optimized_score = current_score
    for suggestion in all_suggestions:
        if suggestion.changes.new_waves:
            suggested_score = calculate_parallelism_score(subtasks, suggestion.changes.new_waves)
            optimized_score = max(optimized_score, suggested_score)
    
    logger.info(f"Generated {len(all_suggestions)} suggestions for task {run_id}")
    
    return SuggestionsResponse(
        suggestions=all_suggestions,
        current_score=current_score,
        optimized_score=optimized_score,
    )


def _recalculate_waves_for_new_subtask(
    current_waves: list[list[int]],
    new_subtask: SubTask,
    all_subtasks: list[SubTask],
) -> list[list[int]]:
    """Calculate which wave the new subtask should be added to.

    Places subtask in the earliest wave where all dependencies are satisfied.

    Args:
        current_waves: Current wave structure
        new_subtask: Newly created subtask
        all_subtasks: All subtasks including the new one

    Returns:
        Updated waves with new subtask added
    """
    new_id = new_subtask["id"]
    depends_on = new_subtask["depends_on"]

    if not depends_on:
        # No dependencies - add to first wave
        if current_waves:
            return [[*current_waves[0], new_id]] + current_waves[1:]
        else:
            return [[new_id]]

    # Find wave index for each dependency
    dep_waves = []
    for dep_id in depends_on:
        for wave_idx, wave in enumerate(current_waves):
            if dep_id in wave:
                dep_waves.append(wave_idx)
                break

    if not dep_waves:
        # Dependencies not in waves yet (shouldn't happen) - add to last wave
        if current_waves:
            return current_waves[:-1] + [[*current_waves[-1], new_id]]
        else:
            return [[new_id]]

    # Place in wave after latest dependency
    target_wave_idx = max(dep_waves) + 1

    # Create a deep copy to avoid modifying input
    new_waves = [wave.copy() for wave in current_waves]

    # Extend waves if necessary
    while len(new_waves) <= target_wave_idx:
        new_waves.append([])

    # Add to target wave
    new_waves[target_wave_idx] = [*new_waves[target_wave_idx], new_id]

    return new_waves
