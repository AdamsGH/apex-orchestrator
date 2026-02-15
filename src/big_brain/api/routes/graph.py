"""APEX API: graph."""
from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException, Request
from big_brain.api.models import GraphResponse, GraphNode, GraphEdge
from big_brain.graph.state import TaskStatus
from big_brain.graph.layout import calculate_layout, LayoutNode, LayoutEdge, Position

logger = logging.getLogger(__name__)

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

# Mapping from node ID to phase_metrics key
NODE_TO_PHASE = {
    "analyzing": "analyze",
    "decomposing": "decompose",
    "reviewing": "review",
    "executing": "execute",
    "validating": "validate",
    "committing": "commit",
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
    """Get orchestrator graph with current node highlighted for a specific run.

    Enhances nodes with execution metrics (cost, duration, tokens) from phase_metrics.
    Adds worker nodes when in executing phase to show parallel execution.
    """
    if run_id not in request.app.state.runs:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")

    try:
        config = {"configurable": {"thread_id": run_id}}
        snapshot = await request.app.state.graph.aget_state(config)

        if snapshot is None or snapshot.values is None:
            raise HTTPException(status_code=404, detail=f"Run state not found for {run_id}")

        state = snapshot.values
        current = STATUS_TO_NODE.get(state["status"])

        # Enrich nodes with phase_metrics
        enriched_nodes = []
        phase_metrics = state.get("phase_metrics", {})

        for node in GRAPH_NODES:
            node_dict = node.model_dump()

            # Map node ID to phase_metrics key (e.g., "decomposing" -> "decompose")
            phase_key = NODE_TO_PHASE.get(node.id)

            # Add metrics if available for this phase
            if phase_key and phase_key in phase_metrics:
                metrics = phase_metrics[phase_key]
                node_dict["data"]["metrics"] = {
                    "cost": metrics.get("cost", 0),
                    "tokens": metrics.get("tokens_used", 0),
                    "duration": metrics.get("duration", 0),
                    "model": metrics.get("model", ""),
                }

            # Add completion status for committing node
            if node.id == "committing":
                if state["status"] == TaskStatus.DONE:
                    node_dict["data"]["completion"] = "success"
                    # Extract branch name from messages
                    messages = state.get("messages", [])
                    for msg in messages:
                        if msg.startswith("Branch: "):
                            node_dict["data"]["branch"] = msg.replace("Branch: ", "")
                            break
                elif state["status"] == TaskStatus.FAILED:
                    node_dict["data"]["completion"] = "failed"
                elif state["status"] == TaskStatus.CANCELLED:
                    node_dict["data"]["completion"] = "cancelled"

            enriched_nodes.append(GraphNode(**node_dict))

        # Calculate layout for all nodes including workers
        layout_nodes = []
        layout_edges = list(GRAPH_EDGES)

        # Add main pipeline nodes to layout calculation
        for node in GRAPH_NODES:
            layout_nodes.append(LayoutNode(node.id, width=120, height=80))

        # Add worker nodes to layout if in executing phase
        edges = list(GRAPH_EDGES)
        if state.get("results"):
            results = state["results"]
            for worker_id in results.keys():
                layout_nodes.append(LayoutNode(f"worker-{worker_id}", width=140, height=80))
                # Add edge from executing to worker
                layout_edges.append(GraphEdge(source="executing", target=f"worker-{worker_id}"))

        # Calculate positions using NetworkX hierarchical layout
        positions = calculate_layout(
            layout_nodes,
            [LayoutEdge(e.source, e.target) for e in layout_edges],
            direction="LR"
        )

        # Apply calculated positions to enriched nodes
        for i, node in enumerate(enriched_nodes):
            if node.id in positions:
                pos = positions[node.id]
                # Update position in the node dict
                enriched_nodes[i] = GraphNode(
                    id=node.id,
                    label=node.label,
                    position={"x": pos.x, "y": pos.y},
                    data=node.data
                )

        # Add worker nodes with calculated positions
        if state.get("results"):
            results = state["results"]
            subtasks = state.get("subtasks", [])

            for worker_id, result in results.items():
                # Get subtask description from subtasks list
                subtask_id = result.get("subtask_id")
                subtask_desc = ""
                if subtask_id and subtasks:
                    for st in subtasks:
                        if st.get("id") == subtask_id:
                            subtask_desc = st.get("description", "")
                            break

                # Get calculated position or use fallback
                worker_position = positions.get(f"worker-{worker_id}", Position(600, 100))

                worker_node = GraphNode(
                    id=f"worker-{worker_id}",
                    label=f"Worker {worker_id}",
                    position={"x": worker_position.x, "y": worker_position.y},
                    data={
                        "status": "success" if result.get("success") else "failed",
                        "type": "worker",
                        "metrics": {
                            "cost": result.get("cost", 0),
                            "duration": result.get("duration", 0),
                            "tokens": result.get("tokens_used", 0),
                            "model": result.get("model", ""),
                        },
                        "subtask": subtask_desc,
                    }
                )
                enriched_nodes.append(worker_node)

                # Connect executing -> worker
                edges.append(GraphEdge(
                    source="executing",
                    target=f"worker-{worker_id}",
                    label=""
                ))

        return GraphResponse(
            nodes=enriched_nodes,
            edges=edges,
            current_node=current,
            status=state["status"].value,  # For ReviewPanel
            subtasks=[
                {
                    "id": st["id"],
                    "description": st["description"],
                    "files": st["files"],
                    "read_files": st["read_files"],
                    "depends_on": st["depends_on"],
                    "model": st["model"],
                    "status": st["status"],
                    "result": st.get("result"),
                }
                for st in state.get("subtasks", [])
            ],  # For ReviewPanel
            waves=state.get("waves", []),  # For ReviewPanel
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to retrieve graph state: {str(e)}")
