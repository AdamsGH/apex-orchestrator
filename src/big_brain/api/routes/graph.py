"""APEX API: graph."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from big_brain.api.models import GraphResponse, GraphNode, GraphEdge
from big_brain.graph.state import TaskStatus

router = APIRouter(prefix="/graph", tags=["graph"])

# Static graph structure with 6 main nodes
GRAPH_NODES = [
    GraphNode(
        id="analyzing",
        label="Analyzing",
        position={"x": 0, "y": 0},
        data={"status": TaskStatus.ANALYZING}
    ),
    GraphNode(
        id="decomposing",
        label="Decomposing",
        position={"x": 200, "y": 0},
        data={"status": TaskStatus.DECOMPOSING}
    ),
    GraphNode(
        id="reviewing",
        label="Reviewing",
        position={"x": 400, "y": 0},
        data={"status": TaskStatus.REVIEWING}
    ),
    GraphNode(
        id="executing",
        label="Executing",
        position={"x": 600, "y": 0},
        data={"status": TaskStatus.EXECUTING}
    ),
    GraphNode(
        id="validating",
        label="Validating",
        position={"x": 800, "y": 0},
        data={"status": TaskStatus.VALIDATING}
    ),
    GraphNode(
        id="committing",
        label="Committing",
        position={"x": 1000, "y": 0},
        data={"status": TaskStatus.COMMITTING}
    ),
]

GRAPH_EDGES = [
    GraphEdge(source="analyzing", target="decomposing"),
    GraphEdge(source="decomposing", target="reviewing"),
    GraphEdge(source="reviewing", target="executing"),
    GraphEdge(source="executing", target="validating"),
    GraphEdge(source="validating", target="committing"),
]

# Mapping from TaskStatus to node ID
STATUS_TO_NODE = {
    TaskStatus.ANALYZING: "analyzing",
    TaskStatus.DECOMPOSING: "decomposing",
    TaskStatus.REVIEWING: "reviewing",
    TaskStatus.EXECUTING: "executing",
    TaskStatus.VALIDATING: "validating",
    TaskStatus.COMMITTING: "committing",
    TaskStatus.DONE: "committing",  # Terminal state
    TaskStatus.FAILED: "committing",  # Terminal state
}


@router.get("", response_model=GraphResponse)
async def get_graph():
    """Get orchestrator graph structure for visualization.
    
    Returns:
        GraphResponse with nodes and edges for React Flow
    """
    return GraphResponse(
        nodes=GRAPH_NODES,
        edges=GRAPH_EDGES,
        current_node=None
    )


@router.get("/{run_id}", response_model=GraphResponse)
async def get_graph_with_run(run_id: str, request: Request):
    """Get orchestrator graph with current node highlighted for a specific run."""
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

    try:
        config = {"configurable": {"thread_id": run_id}}
        snapshot = await request.app.state.graph.aget_state(config)

        if snapshot is None or snapshot.values is None:
            raise HTTPException(status_code=404, detail=f"Run state not found for {run_id}")

        state = snapshot.values
        current = STATUS_TO_NODE.get(state["status"])
        return GraphResponse(nodes=GRAPH_NODES, edges=GRAPH_EDGES, current_node=current)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve graph state: {str(e)}")
