"""APEX Graph Builder — construct LangGraph StateGraph for orchestration."""

from __future__ import annotations

import logging
from typing import Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from big_brain.graph.nodes.analyze import analyze_node
from big_brain.graph.nodes.commit import commit_node
from big_brain.graph.nodes.decompose import decompose_node
from big_brain.graph.nodes.execute import execute_node, route_after_execute
from big_brain.graph.nodes.validate import should_retry, validate_node
from big_brain.graph.nodes.worker import worker_node
from big_brain.graph.state import OrchestratorState, TaskStatus

logger = logging.getLogger(__name__)


def build_graph(*, dry_run: bool = False) -> StateGraph:
    """Build LangGraph StateGraph for APEX orchestrator.
    
    Constructs a graph with the following flow:
    
    START
      ↓
    analyze (gather context)
      ↓
    decompose (break into subtasks)
      ↓
    execute (dispatch workers)
      ↓
    worker (parallel execution via Send)
      ↓
    validate (check results)
      ↓
    [conditional edge]
      ├─ commit → END (success)
      ├─ execute → (retry)
      └─ END (fail)
    
    Returns:
        Compiled StateGraph with MemorySaver checkpointer
        
    Example:
        >>> graph = build_graph()
        >>> state = create_initial_state("Add field to model")
        >>> config = {'configurable': {'thread_id': 'task-123'}}
        >>> result = await graph.ainvoke(state, config)
    """
    # Create state graph
    graph = StateGraph(OrchestratorState)
    
    # Add nodes
    graph.add_node("analyze", analyze_node)
    graph.add_node("decompose", decompose_node)
    graph.add_node("execute", execute_node)
    graph.add_node("worker", worker_node)
    graph.add_node("validate", validate_node)
    graph.add_node("commit", commit_node)
    
    logger.debug("Added 6 nodes to graph")
    
    # Add edges — with failure short-circuits
    graph.add_edge(START, "analyze")
    graph.add_conditional_edges(
        "analyze",
        _route_after_node,
        {"continue": "decompose", "fail": END},
    )
    graph.add_conditional_edges(
        "decompose",
        _route_after_node,
        {"continue": "execute", "fail": END},
    )

    # execute_node updates state, then route_after_execute dispatches Send to workers
    graph.add_conditional_edges("execute", route_after_execute, ["worker", "validate"])

    # All workers converge to validate
    graph.add_edge("worker", "validate")
    
    # Conditional edge from validate
    graph.add_conditional_edges(
        "validate",
        _route_after_validate,
        {
            "commit": "commit",
            "retry": "execute",
            "fail": END,
        }
    )
    
    # commit leads to end
    graph.add_edge("commit", END)
    
    logger.debug("Added edges to graph")
    
    # Compile with memory checkpointer
    checkpointer = MemorySaver()
    compile_kwargs: dict = {"checkpointer": checkpointer}
    if dry_run:
        compile_kwargs["interrupt_after"] = ["decompose"]
    compiled_graph = graph.compile(**compile_kwargs)

    logger.info("Graph compiled successfully with MemorySaver checkpointer")
    
    return compiled_graph


def _route_after_node(state: OrchestratorState) -> Literal["continue", "fail"]:
    """Route after any node: fail → END, otherwise continue."""
    if state.get("status") == TaskStatus.FAILED:
        return "fail"
    return "continue"


def _route_after_validate(state: OrchestratorState) -> Literal["commit", "retry", "fail"]:
    """Route after validation based on validation results.
    
    Args:
        state: Current orchestrator state with validation results
        
    Returns:
        Next node: 'commit' (success), 'retry' (recoverable error), 'fail' (fatal error)
    """
    return should_retry(state)
