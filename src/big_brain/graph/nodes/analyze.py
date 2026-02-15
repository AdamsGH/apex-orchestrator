"""APEX Node: analyze — gather context from codebase."""

from __future__ import annotations

import logging
from typing import Any

from big_brain.context.config import ContextConfig
from big_brain.context.engine import ContextEngine
from big_brain.graph.state import ContextData, OrchestratorState, TaskStatus


logger = logging.getLogger(__name__)


async def analyze_node(state: OrchestratorState) -> dict[str, Any]:
    """Analyze task and gather context from codebase.
    
    This node:
    1. Initializes ContextEngine with configuration
    2. Gathers relevant context for the task using RAG + MCP
    3. Updates state with gathered context
    4. Transitions to DECOMPOSING status
    
    Args:
        state: Current orchestrator state
        
    Returns:
        Partial state update with:
        - context: Gathered ContextData
        - status: TaskStatus.DECOMPOSING
        - messages: Updated message log
    """
    logger.info(f"ANALYZE node started for task: {state['task_description']}")
    
    try:
        # Initialize ContextEngine
        config = ContextConfig()
        engine = ContextEngine(config)
        
        # Initialize engine (ensure Qdrant and MCP are ready)
        await engine.initialize()
        logger.debug("ContextEngine initialized successfully")
        
        # Gather context for the task (uses hybrid search: code + docs)
        context_dict = await engine.get_context_for_task(state['task_description'])
        logger.info(f"Context gathered: {len(context_dict.get('rag_results', []))} RAG results")
        
        # Convert to ContextData TypedDict
        # NOTE: Not saving raw_search_results to reduce memory usage (50-500 MB -> 1-5 MB)
        # Relevant code is extracted below from RAG results
        context_data: ContextData = {
            "relevant_code": {},
            "db_models": context_dict.get("db_models", []),
            "pydantic_schemas": context_dict.get("pydantic_schemas", []),
            "api_endpoints": context_dict.get("api_endpoints", []),
            "react_components": context_dict.get("react_components", []),
            "raw_search_results": []  # Empty to save memory - relevant code extracted below
        }
        
        # Extract relevant code from RAG results (truncated to save memory)
        # Full text not needed - decompose.py only uses first 500 chars anyway
        total_chars_saved = 0
        for result in context_dict.get("rag_results", []):
            file_path = result.get("file", "")
            if file_path:
                # Store only first 500 chars to match what decompose.py uses
                full_text = result.get("text", "")
                context_data["relevant_code"][file_path] = full_text[:500]
                total_chars_saved += max(0, len(full_text) - 500)
        
        if total_chars_saved > 0:
            logger.info(f"Memory optimization: saved ~{total_chars_saved / 1024 / 1024:.2f} MB by truncating context")
        
        # Add DB model if found
        if context_dict.get("db_model"):
            context_data["db_models"].append(context_dict["db_model"].get("name", ""))
        
        # Add Pydantic model if found
        if context_dict.get("pydantic_model"):
            context_data["pydantic_schemas"].append(context_dict["pydantic_model"].get("name", ""))
        
        # Add TS type if found
        if context_dict.get("ts_type"):
            context_data["react_components"].append(context_dict["ts_type"].get("name", ""))
        
        # Close engine
        await engine.close()
        
        message = f"Context analysis complete: {len(context_data['relevant_code'])} files, " \
                  f"{len(context_data['db_models'])} models, " \
                  f"{len(context_data['pydantic_schemas'])} schemas"
        
        logger.info(message)
        
        return {
            "context": context_data,
            "status": TaskStatus.DECOMPOSING,
            "messages": [message]
        }
        
    except Exception as e:
        logger.error(f"ANALYZE node failed: {e}", exc_info=True)
        error_message = f"Analysis failed: {str(e)}"
        
        return {
            "context": {
                "relevant_code": {},
                "db_models": [],
                "pydantic_schemas": [],
                "api_endpoints": [],
                "react_components": [],
                "raw_search_results": []
            },
            "status": TaskStatus.FAILED,
            "messages": [error_message]
        }
