"""APEX API: stream."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import AsyncGenerator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from big_brain.api.models import StreamEvent
from big_brain.graph.state import TaskStatus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/stream", tags=["stream"])

# Track last sent state per run to avoid duplicates
_last_sent: dict[str, dict] = {}


@router.get("/{run_id}")
async def stream_task_events(run_id: str, request: Request) -> StreamingResponse:
    """Stream task events via Server-Sent Events.
    
    Polls task state every 0.5 seconds and sends events when state changes.
    Closes stream when task is done or failed.
    
    Args:
        run_id: Unique task run identifier
        request: FastAPI request object for accessing app state
        
    Returns:
        StreamingResponse with text/event-stream content type
        
    Raises:
        HTTPException: If task not found
    """
    if run_id not in request.app.state.runs:
        logger.warning(f"Stream requested for non-existent task {run_id}")
        raise HTTPException(status_code=404, detail=f"Task {run_id} not found")
    
    async def event_generator() -> AsyncGenerator[str, None]:
        """Generate SSE events from task state changes."""
        logger.info(f"Starting event stream for task {run_id}")

        # Initialize last sent state only if not exists (preserve across reconnections)
        if run_id not in _last_sent:
            _last_sent[run_id] = {
                "status": None,
                "message_count": 0,
                "result_count": 0,
            }
            logger.debug(f"Initialized fresh _last_sent for {run_id}")
        else:
            logger.debug(f"Reusing existing _last_sent for {run_id} (reconnection)")

        
        try:
            while True:
                # Get current state from checkpointer
                if run_id not in request.app.state.runs:
                    logger.warning(f"Task {run_id} disappeared from state")
                    break

                try:
                    config = {"configurable": {"thread_id": run_id}}
                    snapshot = await request.app.state.graph.aget_state(config)

                    if snapshot is None or snapshot.values is None:
                        logger.warning(f"No state found in checkpointer for task {run_id}")
                        break

                    state = snapshot.values
                except Exception as e:
                    logger.error(f"Failed to get state for {run_id}: {e}")
                    await asyncio.sleep(0.5)
                    continue

                current_status = state["status"]
                current_message_count = len(state["messages"])
                current_result_count = len(state["results"])
                
                last = _last_sent[run_id]
                
                # Send status change event
                if current_status != last["status"]:
                    event = StreamEvent(
                        type="status_changed",
                        data={
                            "status": current_status.value,
                            "timestamp": int(time.time() * 1000),  # milliseconds since epoch
                        }
                    )
                    yield f"data: {json.dumps(event.model_dump())}\n\n"
                    last["status"] = current_status
                    logger.debug(f"Task {run_id} status changed to {current_status.value}")
                
                # Send new messages
                if current_message_count > last["message_count"]:
                    new_messages = state["messages"][last["message_count"]:]
                    for msg in new_messages:
                        event = StreamEvent(
                            type="message",
                            data={"message": msg}
                        )
                        yield f"data: {json.dumps(event.model_dump())}\n\n"
                    last["message_count"] = current_message_count
                    logger.debug(f"Task {run_id} sent {len(new_messages)} new messages")
                
                # Send new results
                if current_result_count > last["result_count"]:
                    new_result_ids = list(state["results"].keys())[last["result_count"]:]
                    for result_id in new_result_ids:
                        result = state["results"][result_id]
                        event = StreamEvent(
                            type="worker_completed",
                            data={
                                "subtask_id": result["subtask_id"],
                                "success": result["success"],
                                "changed_files": result["changed_files"],
                                "error": result["error"],
                                "cost": result.get("cost", 0),
                                "duration": result.get("duration", 0),
                                "tokens_used": result.get("tokens_used", 0),
                                "call_count": result.get("call_count", 0),
                                "model": result.get("model", ""),
                            }
                        )
                        yield f"data: {json.dumps(event.model_dump())}\n\n"
                    last["result_count"] = current_result_count
                    logger.debug(f"Task {run_id} sent {len(new_result_ids)} new results")
                
                # Check if task is complete
                if current_status in (TaskStatus.DONE, TaskStatus.FAILED):
                    event = StreamEvent(
                        type="task_completed",
                        data={
                            "status": current_status.value,
                            "total_messages": current_message_count,
                            "total_results": current_result_count,
                        }
                    )
                    yield f"data: {json.dumps(event.model_dump())}\n\n"
                    logger.info(f"Task {run_id} stream closed (status: {current_status.value})")
                    break
                
                # Poll interval
                await asyncio.sleep(0.5)
        
        except asyncio.CancelledError:
            logger.info(f"Stream for task {run_id} cancelled (client disconnected)")
            # Don't delete _last_sent - preserve for reconnection
            raise
        except Exception as e:
            logger.error(f"Error in event stream for task {run_id}: {e}", exc_info=True)
            event = StreamEvent(
                type="error",
                data={"error": str(e)}
            )
            yield f"data: {json.dumps(event.model_dump())}\n\n"
        finally:
            # Only cleanup _last_sent if task completed (not on disconnect)
            # Check if task is in final state before cleanup
            try:
                config = {"configurable": {"thread_id": run_id}}
                snapshot = await request.app.state.graph.aget_state(config)
                if snapshot and snapshot.values:
                    final_status = snapshot.values.get("status")
                    if final_status in (TaskStatus.DONE, TaskStatus.FAILED, TaskStatus.CANCELLED):
                        # Task completed - safe to cleanup tracking
                        if run_id in _last_sent:
                            del _last_sent[run_id]
                        logger.debug(f"Event stream for task {run_id} closed (task completed)")
                    else:
                        logger.debug(f"Event stream for task {run_id} closed (client disconnected, task still {final_status})")
                else:
                    logger.debug(f"Event stream for task {run_id} closed (no state)")
            except Exception as e:
                logger.warning(f"Failed to check final status for {run_id}: {e}")
                logger.debug(f"Event stream for task {run_id} closed")
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        }
    )
