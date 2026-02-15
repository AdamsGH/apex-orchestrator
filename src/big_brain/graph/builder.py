"""APEX Graph Builder — construct LangGraph StateGraph for orchestration."""

from __future__ import annotations

import logging
from typing import Literal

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


def build_graph(checkpointer=None, *, dry_run: bool = False) -> StateGraph:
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
        Compiled StateGraph with AsyncSqliteSaver checkpointer
        
    Example:
        >>> graph = build_graph()
        >>> state = create_initial_state("Add field to model")
        >>> config = {'configurable': {'thread_id': 'task-123'}}
        >>> result = await graph.ainvoke(state, config)
    """
    # Create state graph
    graph = StateGraph(OrchestratorState)
    logger.debug("Created new StateGraph with OrchestratorState schema")
    
    # Add nodes
    graph.add_node("analyze", analyze_node)
    logger.debug(f"Added 'analyze' node: {analyze_node.__name__}")
    graph.add_node("decompose", decompose_node)
    logger.debug(f"Added 'decompose' node: {decompose_node.__name__}")
    graph.add_node("execute", execute_node)
    logger.debug(f"Added 'execute' node: {execute_node.__name__}")
    graph.add_node("worker", worker_node)
    logger.debug(f"Added 'worker' node: {worker_node.__name__}")
    graph.add_node("validate", validate_node)
    logger.debug(f"Added 'validate' node: {validate_node.__name__}")
    graph.add_node("commit", commit_node)
    logger.debug(f"Added 'commit' node: {commit_node.__name__}")

    logger.debug("Added 6 nodes to graph")
    
    # Add edges — with failure short-circuits
    graph.add_edge(START, "analyze")
    logger.debug("Added edge: START → analyze")
    
    graph.add_conditional_edges(
        "analyze",
        _route_after_node,
        {"continue": "decompose", "fail": END},
    )
    logger.debug("Added conditional edges from analyze: continue→decompose, fail→END")
    
    graph.add_conditional_edges(
        "decompose",
        _route_after_decompose,
        {"execute": "execute", "wait": END, "fail": END},
    )
    logger.debug("Added conditional edges from decompose: execute→execute, wait→END, fail→END")

    # execute_node updates state, then route_after_execute dispatches Send to workers
    graph.add_conditional_edges("execute", route_after_execute, ["worker", "validate"])
    logger.debug("Added conditional edges from execute: route_after_execute → [worker, validate]")

    # All workers converge to validate
    graph.add_edge("worker", "validate")
    logger.debug("Added edge: worker → validate")
    
    # Conditional edge from validate
    graph.add_conditional_edges(
        "validate",
        _route_after_validate,
        {
            "commit": "commit",
            "execute": "execute",
            "retry": "execute",
            "fail": END,
        }
    )
    logger.debug("Added conditional edges from validate: commit→commit, execute→execute, retry→execute, fail→END")
    
    # commit leads to end
    graph.add_edge("commit", END)
    logger.debug("Added edge: commit → END")
    
    logger.debug("Added edges to graph")

    # Use provided checkpointer (created in lifespan)
    if checkpointer is None:
        logger.warning("No checkpointer provided, graph will not persist state")
        compile_kwargs: dict = {}
    else:
        logger.debug(f"Using provided checkpointer: {type(checkpointer).__name__}")
        compile_kwargs: dict = {"checkpointer": checkpointer}

    # Review mode is now controlled via conditional routing (_route_after_decompose)
    # No interrupt_after needed - tasks with require_review=True will route to END (wait state)
    # /approve endpoint will update status and call graph.ainvoke(None, config) to continue

    if dry_run:
        logger.debug("Dry-run mode enabled (interrupts not needed for testing)")

    logger.debug(f"Compiling graph with parameters: {compile_kwargs}")
    compiled_graph = graph.compile(**compile_kwargs)

    checkpointer_info = type(checkpointer).__name__ if checkpointer else "None"
    logger.info(f"Graph compiled successfully (checkpointer={checkpointer_info})")

    return compiled_graph


def _route_after_node(state: OrchestratorState) -> Literal["continue", "fail"]:
    """Route after any node: fail → END, otherwise continue."""
    if state.get("status") == TaskStatus.FAILED:
        return "fail"
    return "continue"


def _route_after_decompose(state: OrchestratorState) -> Literal["execute", "wait", "fail"]:
    """Route after decompose: REVIEWING→wait, EXECUTING→execute, FAILED→fail."""
    status = state.get("status")
    if status == TaskStatus.FAILED:
        return "fail"
    elif status == TaskStatus.REVIEWING:
        # Wait for manual approval via /approve endpoint
        logger.info("Task waiting for review approval")
        return "wait"
    elif status == TaskStatus.EXECUTING:
        # Auto-approved or review disabled, proceed directly
        logger.info("Task proceeding to execution (review disabled or auto-approved)")
        return "execute"
    else:
        logger.warning(f"Unexpected status after decompose: {status}, defaulting to wait")
        return "wait"


def _route_after_validate(state: OrchestratorState) -> Literal["commit", "execute", "retry", "fail"]:
    """Route after validation based on validation results.

    Args:
        state: Current orchestrator state with validation results

    Returns:
        Next node: 'commit' (success), 'execute' (pending waves), 'retry' (recoverable error), 'fail' (fatal error)
    """
    return should_retry(state)
