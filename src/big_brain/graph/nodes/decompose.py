"""APEX Node: decompose — break task into subtasks.

The task decomposition process involves:
1. Preparing input prompt with task description and gathered context
2. Calling an LLM (via ChatLiteLLM / LiteLLM) to analyze the task and produce structured output
3. Processing the LLM response to create subtasks with dependencies
4. Organizing subtasks into execution waves (parallelizable groups)
5. Converting the structured output into SubTask TypedDicts for workflow execution
"""

from __future__ import annotations

import logging
import time
from typing import Any

from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

from big_brain.api.routes.cache import record_cache_event
from big_brain.config import config
from big_brain.context.worker_context import build_worker_context
from big_brain.graph.state import OrchestratorState, PhaseMetrics, SubTask, SubTaskStatus, TaskStatus
from big_brain.utils.llm import UsageTrackingCallback, create_llm, get_model_pricing
from big_brain.workers.routing import get_orchestrator_model


logger = logging.getLogger(__name__)


class SubTaskResponse(BaseModel):
    """A single subtask from decomposition."""

    id: int = Field(description="Unique subtask identifier")
    description: str = Field(description="What this subtask should do")
    files: list[str] = Field(default_factory=list, description="Files to modify")
    read_files: list[str] = Field(default_factory=list, description="Files to read for context")
    depends_on: list[int] = Field(default_factory=list, description="IDs of subtasks this depends on")
    model: str = Field(default="haiku", description="Model to use: sonnet, haiku, cheap, large")

    model_config = {"extra": "forbid"}


class DecomposeResponse(BaseModel):
    """Structured response from decomposition LLM call."""

    subtasks: list[SubTaskResponse] = Field(
        description="List of subtasks with id, description, files, read_files, depends_on, model"
    )
    waves: list[list[int]] = Field(
        description="List of execution waves, each wave contains subtask IDs to run in parallel"
    )

    model_config = {"extra": "forbid"}


async def decompose_node(state: OrchestratorState) -> dict[str, Any]:
    """Decompose task into subtasks using LLM.
    
    This node:
    1. Reads the decompose.md prompt template
    2. Formats it with task description and gathered context
    3. Calls Claude Sonnet 4 via OpenRouter with structured output
    4. Parses subtasks and execution waves
    5. Converts to SubTask TypedDicts
    6. Transitions to REVIEWING status
    
    Args:
        state: Current orchestrator state with context already gathered
        
    Returns:
        Partial state update with:
        - subtasks: List of SubTask TypedDicts
        - waves: List of execution waves
        - status: TaskStatus.REVIEWING
        - messages: Updated message log
    """
    logger.info("DECOMPOSE node started")
    start_time = time.time()

    try:
        # Read decompose prompt
        prompt_path = config.prompts_dir / "decompose.md"

        if not prompt_path.exists():
            logger.warning(f"Decompose prompt not found at {prompt_path}, using default prompt")
            prompt_template = _get_default_decompose_prompt()
        else:
            with open(prompt_path, "r", encoding="utf-8") as f:
                prompt_template = f.read()

        logger.debug(f"Loaded decompose prompt from {prompt_path}")

        # Format prompt with context
        context_str = _format_context(state["context"])

        prompt = prompt_template.format(
            task_description=state["task_description"],
            context=context_str
        )

        logger.debug(f"Formatted prompt length: {len(prompt)} characters")

        model_name = get_orchestrator_model()
        logger.debug("Calling model: %s", model_name)

        llm = create_llm(model=model_name, temperature=0, timeout=config.decompose.timeout)

        # Use callback-based tracking (reliable with OpenRouter/Bifrost)
        usage_tracker = UsageTrackingCallback()
        llm_response = await llm.ainvoke(
            [HumanMessage(content=prompt)],
            config={"callbacks": [usage_tracker]},
        )

        # Detect LiteLLM cache hit
        resp_meta = getattr(llm_response, "response_metadata", {}) or {}
        hidden_params = resp_meta.get("_hidden_params", {}) or {}
        decompose_cache_hit = bool(hidden_params.get("cache_hit"))
        if decompose_cache_hit:
            logger.info("Decompose: LiteLLM cache HIT")

        # Extract metrics: try callback first, then usage_metadata fallback
        cb_metrics = usage_tracker.get_metrics()

        if cb_metrics["total_tokens"] > 0:
            prompt_tokens = cb_metrics["prompt_tokens"]
            completion_tokens = cb_metrics["completion_tokens"]
            total_tokens = cb_metrics["total_tokens"]
        else:
            # Fallback: try usage_metadata from AIMessage
            usage = getattr(llm_response, "usage_metadata", None)
            if usage:
                prompt_tokens = getattr(usage, "input_tokens", 0)
                completion_tokens = getattr(usage, "output_tokens", 0)
                total_tokens = prompt_tokens + completion_tokens
            else:
                logger.warning("No usage data in decompose response (callback and usage_metadata both empty)")
                prompt_tokens = 0
                completion_tokens = 0
                total_tokens = 0

        # Calculate cost
        pricing = get_model_pricing(model_name)
        cost = (prompt_tokens * pricing["input"] + completion_tokens * pricing["output"]) / 1_000_000

        metrics = {
            "total_tokens": total_tokens,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_cost": cost,
            "call_count": max(cb_metrics["call_count"], 1),
            "model_calls": {model_name: 1},
        }
        logger.info(f"Decompose metrics: tokens={total_tokens} [{prompt_tokens}+{completion_tokens}], cost=${cost:.4f}")

        # Record cache event for tracking
        record_cache_event(
            hit=decompose_cache_hit,
            phase="decompose",
            model=model_name,
            tokens_saved=metrics["total_tokens"] if decompose_cache_hit else 0,
        )

        raw_content = llm_response.content

        # Strip markdown code blocks and extract pure JSON
        # Handle cases like:
        # ```json\n{...}\n```
        # {...}\n\nSome explanation text
        # ```json\n{...}\n```\nSome explanation
        raw_content = raw_content.strip()

        # Remove markdown code fence if present
        if raw_content.startswith('```'):
            # Find first newline after opening fence
            first_newline = raw_content.find('\n')
            if first_newline != -1:
                raw_content = raw_content[first_newline + 1:]
            # Remove closing fence if present
            if '```' in raw_content:
                raw_content = raw_content[:raw_content.rfind('```')]

        # Extract JSON object: find first { and last }
        first_brace = raw_content.find('{')
        last_brace = raw_content.rfind('}')

        if first_brace == -1 or last_brace == -1:
            logger.error(f"No JSON object found in LLM response. Content: {raw_content[:200]}")
            raise ValueError("LLM response does not contain a JSON object")

        json_content = raw_content[first_brace:last_brace + 1]

        logger.debug(f"Extracted JSON length: {len(json_content)} chars")

        response = DecomposeResponse.model_validate_json(json_content)

        logger.info("LLM returned %d subtasks in %d waves", len(response.subtasks), len(response.waves))
        
        # Convert response subtasks to SubTask TypedDicts
        subtasks: list[SubTask] = []

        for st in response.subtasks:
            subtask: SubTask = {
                "id": st.id,
                "description": st.description,
                "files": st.files,
                "read_files": st.read_files,
                "depends_on": st.depends_on,
                "model": st.model,
                "status": SubTaskStatus.PENDING,
                "result": None,
                "validation_feedback": None,
            }
            subtasks.append(subtask)
            logger.debug(f"Created subtask {subtask['id']}: {subtask['description'][:50]}...")

        # Build rich context for each subtask
        logger.info(f"Building worker context for {len(subtasks)} subtasks")
        for subtask in subtasks:
            try:
                worker_context = build_worker_context(subtask, state["context"])
                subtask["worker_context"] = worker_context
                logger.debug(
                    "Built context for subtask %d: %d chars total",
                    subtask["id"],
                    sum(len(v) for v in worker_context.values())
                )
            except Exception as e:
                logger.warning(f"Failed to build context for subtask {subtask['id']}: {e}")
                # Set empty context as fallback
                subtask["worker_context"] = {"patterns": "", "definitions": "", "examples": ""}

        duration = time.time() - start_time

        # Create phase metrics
        phase_metric: PhaseMetrics = {
            "tokens_used": metrics["total_tokens"],
            "prompt_tokens": metrics["prompt_tokens"],
            "completion_tokens": metrics["completion_tokens"],
            "cost": metrics["total_cost"],
            "duration": duration,
            "model": model_name,
            "call_count": metrics["call_count"],
            "cache_hit": decompose_cache_hit,
        }

        message = f"Task decomposed into {len(subtasks)} subtasks across {len(response.waves)} waves (tokens={metrics['total_tokens']}, cost=${metrics['total_cost']:.4f})"
        logger.info(message)

        # Determine status based on require_review flag
        require_review = state.get("require_review", True)
        next_status = TaskStatus.REVIEWING if require_review else TaskStatus.EXECUTING

        if not require_review:
            logger.info("Review mode disabled, proceeding directly to execution")

        return {
            "subtasks": subtasks,
            "waves": response.waves,
            "phase_metrics": {"decompose": phase_metric},
            "status": next_status,
            "messages": [message]
        }
        
    except Exception as e:
        logger.error(f"DECOMPOSE node failed: {e}", exc_info=True)
        error_message = f"Decomposition failed: {str(e)}"
        
        return {
            "subtasks": [],
            "waves": [],
            "status": TaskStatus.FAILED,
            "messages": [error_message]
        }


def _format_context(context: dict[str, Any]) -> str:
    """Format context data into a readable string for the prompt.
    
    Args:
        context: ContextData dictionary
        
    Returns:
        Formatted context string
    """
    lines = []
    
    # Add relevant code files
    if context.get("relevant_code"):
        lines.append("## Relevant Code Files")
        for file_path, content in context["relevant_code"].items():
            lines.append(f"\n### {file_path}")
            lines.append(content[:500])  # Truncate to first 500 chars
            if len(content) > 500:
                lines.append("... (truncated)")
    
    # Add database models
    if context.get("db_models"):
        lines.append("\n## Database Models")
        lines.extend(f"- {model}" for model in context["db_models"])
    
    # Add Pydantic schemas
    if context.get("pydantic_schemas"):
        lines.append("\n## Pydantic Schemas")
        lines.extend(f"- {schema}" for schema in context["pydantic_schemas"])
    
    # Add API endpoints
    if context.get("api_endpoints"):
        lines.append("\n## API Endpoints")
        lines.extend(f"- {endpoint}" for endpoint in context["api_endpoints"])
    
    # Add React components
    if context.get("react_components"):
        lines.append("\n## React Components")
        lines.extend(f"- {component}" for component in context["react_components"])
    
    return "\n".join(lines) if lines else "No context available"


def _get_default_decompose_prompt() -> str:
    """Get default decompose prompt if file not found.
    
    Returns:
        Default prompt template
    """
    return """# Decompose Task

You are an expert software architect. Break down the following task into subtasks.

## Task
{task_description}

## Project Context
{context}

## Output Format
Return JSON with:
- subtasks: array of objects with id, description, files, read_files, depends_on, model
- waves: array of arrays, each inner array contains subtask IDs to run in parallel

Example:
{{
  "subtasks": [
    {{
      "id": 1,
      "description": "Add field to SQLAlchemy model",
      "files": ["src/database/models.py"],
      "read_files": ["src/database/base.py"],
      "depends_on": [],
      "model": "sonnet"
    }},
    {{
      "id": 2,
      "description": "Create Alembic migration",
      "files": ["migrations/versions/"],
      "read_files": ["src/database/models.py"],
      "depends_on": [1],
      "model": "haiku"
    }}
  ],
  "waves": [[1], [2]]
}}

Guidelines:
- Each subtask should be focused and independent
- Use "sonnet" model for complex tasks, "haiku" for simple ones
- Group independent subtasks into the same wave for parallel execution
- Ensure dependencies are correct (depends_on references earlier subtask IDs)
- Include all necessary files for each subtask
"""
