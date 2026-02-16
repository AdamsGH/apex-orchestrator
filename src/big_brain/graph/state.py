"""APEX Orchestrator State — центральный контракт для LangGraph графа."""

from __future__ import annotations

import operator
from enum import Enum
from typing import Annotated, Any, TypedDict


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
        cache_hit: Whether this call was served from LiteLLM cache
    """

    tokens_used: int
    prompt_tokens: int
    completion_tokens: int
    cost: float
    duration: float
    model: str
    call_count: int
    cache_hit: bool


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
        cache_hit: Whether this worker call was served from LiteLLM cache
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
    cache_hit: bool


class MCPModelResult(TypedDict, total=False):
    """Single MCP model result.

    Attributes:
        name: Model class name
        definition: Full model definition (source code)
        file: File path where model is defined
        line: Line number where model starts
    """

    name: str
    definition: str
    file: str
    line: int


class MCPSchemaResult(TypedDict, total=False):
    """Single MCP schema result.

    Attributes:
        name: Schema class name
        definition: Full schema definition (source code)
        file: File path where schema is defined
    """

    name: str
    definition: str
    file: str


class MCPEndpointResult(TypedDict, total=False):
    """Single MCP endpoint result.

    Attributes:
        path: API endpoint path
        method: HTTP method
        code: Endpoint implementation code
    """

    path: str
    method: str
    code: str


class MCPTypeResult(TypedDict, total=False):
    """Single MCP type result.

    Attributes:
        name: Type/interface name
        definition: Full type definition (source code)
    """

    name: str
    definition: str


class MCPResults(TypedDict, total=False):
    """MCP results from analyze phase.

    Attributes:
        db_models: Database model definitions
        pydantic_schemas: Pydantic schema definitions
        api_endpoints: API endpoint implementations
        ts_types: TypeScript type definitions
    """

    db_models: list[MCPModelResult]
    pydantic_schemas: list[MCPSchemaResult]
    api_endpoints: list[MCPEndpointResult]
    ts_types: list[MCPTypeResult]


class WorkerContext(TypedDict, total=False):
    """Rich context for worker execution.

    Attributes:
        patterns: Project patterns relevant to this subtask
        definitions: Model/schema/type definitions needed
        examples: Code examples from RAG filtered by files
        file_contents: Pre-read target file contents (avoids worker read calls)
    """

    patterns: str
    definitions: str
    examples: str
    file_contents: str


class SubTask(TypedDict, total=False):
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
        worker_context: Rich context for worker execution (NEW)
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
    worker_context: WorkerContext


class ContextData(TypedDict, total=False):
    """Context gathered from codebase for task execution.

    Attributes:
        relevant_code: Mapping of file paths to their content
        db_models: List of database model names found in codebase (backward compat)
        pydantic_schemas: List of Pydantic schema names found (backward compat)
        api_endpoints: List of API endpoint paths found
        react_components: List of React component names found
        raw_search_results: Raw results from RAG vector search
        mcp_results: Full MCP results with definitions (NEW)
        project_patterns: Project patterns by category (backend, frontend, etc.) (NEW)
    """

    relevant_code: dict[str, str]
    db_models: list[str]
    pydantic_schemas: list[str]
    api_endpoints: list[str]
    react_components: list[str]
    raw_search_results: list[dict[str, Any]]
    mcp_results: MCPResults
    project_patterns: dict[str, str]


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
    retry_count: int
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
