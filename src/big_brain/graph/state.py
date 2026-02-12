"""APEX Orchestrator State — центральный контракт для LangGraph графа."""

from __future__ import annotations

import operator
from enum import Enum
from typing import Annotated, TypedDict


class TaskStatus(str, Enum):
    """Status of the overall orchestration task.

    Attributes:
        ANALYZING: Gathering context from codebase
        DECOMPOSING: Breaking task into subtasks
        REVIEWING: Waiting for human review (optional)
        EXECUTING: Running parallel workers
        VALIDATING: Checking results for conflicts and correctness
        COMMITTING: Creating git commit with changes
        DONE: Task completed successfully
        FAILED: Task failed and cannot be retried
        CANCELLED: Task was cancelled by user
    """

    ANALYZING = "analyzing"
    DECOMPOSING = "decomposing"
    REVIEWING = "reviewing"
    EXECUTING = "executing"
    VALIDATING = "validating"
    COMMITTING = "committing"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SubTaskStatus(str, Enum):
    """Status of individual subtask execution.
    
    Attributes:
        PENDING: Waiting to be executed
        RUNNING: Currently being executed by worker
        DONE: Completed successfully
        FAILED: Failed during execution
    """
    
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class PhaseMetrics(TypedDict):
    """Metrics for a single orchestration phase (analyze, decompose, validate).

    Attributes:
        tokens_used: Total tokens consumed (input + output)
        prompt_tokens: Input tokens used
        completion_tokens: Output tokens generated
        cost: Cost in USD for this phase
        duration: Phase execution time in seconds
        model: Model used for this phase
        call_count: Number of LLM API calls made
    """

    tokens_used: int
    prompt_tokens: int
    completion_tokens: int
    cost: float
    duration: float
    model: str
    call_count: int


class WorkerResult(TypedDict):
    """Result of a single worker execution.

    Attributes:
        subtask_id: ID of the subtask that was executed
        success: Whether execution was successful
        changed_files: List of files modified by the worker
        error: Error message if execution failed, None otherwise
        tokens_used: Total tokens consumed (input + output)
        prompt_tokens: Input tokens used
        completion_tokens: Output tokens generated
        cost: Cost in USD for this execution
        duration: Execution time in seconds
        model: Model used for execution
        call_count: Number of LLM calls made during execution
    """

    subtask_id: int
    success: bool
    changed_files: list[str]
    error: str | None
    tokens_used: int
    prompt_tokens: int
    completion_tokens: int
    cost: float
    duration: float
    model: str
    call_count: int


class SubTask(TypedDict):
    """Definition and status of a single subtask.

    Attributes:
        id: Unique subtask identifier
        description: Human-readable description of what to do
        files: List of files to modify (write access)
        read_files: List of files to read for context (read-only)
        depends_on: List of subtask IDs that must complete first
        model: LLM model to use for this subtask (default: 'sonnet')
        status: Current execution status
        result: Execution result if completed, None otherwise
        validation_feedback: Errors from previous validation attempt (for retry)
    """

    id: int
    description: str
    files: list[str]
    read_files: list[str]
    depends_on: list[int]
    model: str
    status: SubTaskStatus
    result: WorkerResult | None
    validation_feedback: list[str] | None


class ContextData(TypedDict):
    """Context gathered from codebase for task execution.
    
    Attributes:
        relevant_code: Mapping of file paths to their content
        db_models: List of database model names found in codebase
        pydantic_schemas: List of Pydantic schema names found
        api_endpoints: List of API endpoint paths found
        react_components: List of React component names found
        raw_search_results: Raw results from RAG vector search
    """
    
    relevant_code: dict[str, str]
    db_models: list[str]
    pydantic_schemas: list[str]
    api_endpoints: list[str]
    react_components: list[str]
    raw_search_results: list[dict]


def _merge_dicts(left: dict, right: dict) -> dict:
    """Reducer that merges two dicts (right wins on conflict)."""
    merged = left.copy()
    merged.update(right)
    return merged


class OrchestratorState(TypedDict):
    """Central state for APEX orchestrator LangGraph.

    This is the single source of truth for all data flowing through the graph.
    Fields with Annotated[..., operator.add] are reducers that accumulate values.

    Attributes:
        task_description: Original task from user
        context: Gathered context from codebase
        subtasks: List of decomposed subtasks
        waves: List of execution waves (each wave is a list of subtask IDs)
        results: Mapping of subtask ID to execution result
        phase_metrics: Metrics for each phase (analyze, decompose, validate)
        validation_errors: List of validation errors found
        retry_count: Number of retries attempted (accumulates)
        status: Current status of the orchestration
        messages: Log messages (accumulates)
        require_review: Whether to pause after decompose for manual approval
    """

    task_description: str
    context: ContextData
    subtasks: list[SubTask]
    waves: list[list[int]]
    results: Annotated[dict[int, WorkerResult], _merge_dicts]
    phase_metrics: Annotated[dict[str, PhaseMetrics], _merge_dicts]
    validation_errors: list[str]
    retry_count: Annotated[int, operator.add]
    status: TaskStatus
    messages: Annotated[list[str], operator.add]
    require_review: bool


def create_initial_state(task: str, require_review: bool = True) -> OrchestratorState:
    """Create initial orchestrator state for a new task.

    Args:
        task: Task description from user
        require_review: Whether to pause after decompose for manual approval

    Returns:
        Initial OrchestratorState with all fields set to defaults

    Example:
        >>> state = create_initial_state("Добавь поле description к модели Tag")
        >>> print(state["task_description"])
        Добавь поле description к модели Tag
        >>> print(state["status"])
        TaskStatus.ANALYZING
    """
    return OrchestratorState(
        task_description=task,
        context=ContextData(
            relevant_code={},
            db_models=[],
            pydantic_schemas=[],
            api_endpoints=[],
            react_components=[],
            raw_search_results=[]
        ),
        subtasks=[],
        waves=[],
        results={},
        phase_metrics={},
        validation_errors=[],
        retry_count=0,
        status=TaskStatus.ANALYZING,
        messages=[f"Task started: {task}"],
        require_review=require_review
    )
