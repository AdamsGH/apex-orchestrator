"""APEX API Pydantic models."""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field
from big_brain.graph.state import (
    TaskStatus,
    SubTaskStatus,
    PhaseMetrics,
)


class PhaseMetricsResponse(BaseModel):
    """Response model for PhaseMetrics."""
    tokens_used: int
    prompt_tokens: int
    completion_tokens: int
    cost: float
    duration: float
    model: str
    call_count: int


class WorkerResultResponse(BaseModel):
    """Response model for WorkerResult."""
    subtask_id: int
    success: bool
    changed_files: list[str]
    error: Optional[str] = None
    tokens_used: int
    prompt_tokens: int
    completion_tokens: int
    cost: float
    duration: float
    model: str
    call_count: int


class SubTaskResponse(BaseModel):
    """Response model for SubTask."""
    id: int
    description: str
    files: list[str]
    read_files: list[str]
    depends_on: list[int]
    model: str
    status: SubTaskStatus
    result: Optional[WorkerResultResponse] = None


class ContextDataResponse(BaseModel):
    """Response model for ContextData."""
    relevant_code: dict[str, str]
    db_models: list[str]
    pydantic_schemas: list[str]
    api_endpoints: list[str]
    react_components: list[str]
    raw_search_results: list[dict]


class RunResponse(BaseModel):
    """Response model for a complete orchestrator run."""
    task_description: str
    context: ContextDataResponse
    subtasks: list[SubTaskResponse]
    waves: list[list[int]]
    results: dict[int, WorkerResultResponse]
    phase_metrics: dict[str, PhaseMetricsResponse]
    validation_errors: list[str]
    retry_count: int
    status: TaskStatus
    messages: list[str]


class RunSummaryResponse(BaseModel):
    """Summary response for a run (for list endpoints)."""
    run_id: str
    task_description: str
    status: TaskStatus
    retry_count: int
    total_subtasks: int = Field(default=0)
    successful_subtasks: int = Field(default=0)
    total_cost: float = Field(default=0.0)
    avg_duration: float = Field(default=0.0)


class StatsResponse(BaseModel):
    """Aggregated statistics across all runs."""
    total_runs: int
    successful: int
    failed: int
    total_cost: float
    avg_duration: float


class SkillResponse(BaseModel):
    """Response model for a skill file."""
    name: str
    path: str
    size: int


class GraphNode(BaseModel):
    """Node in the orchestrator graph."""
    id: str
    type: str = "default"
    label: str
    position: dict[str, float]
    data: dict = Field(default_factory=dict)


class GraphEdge(BaseModel):
    """Edge in the orchestrator graph."""
    source: str
    target: str
    label: Optional[str] = None


class GraphResponse(BaseModel):
    """Response model for graph structure."""
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    current_node: Optional[str] = None


class TaskCreate(BaseModel):
    """Request model for creating a new task."""
    description: str = Field(..., min_length=1, description="Task description in natural language")


class TaskResponse(BaseModel):
    """Response model for a task with run state."""
    run_id: str
    task_description: str
    context: ContextDataResponse
    subtasks: list[SubTaskResponse]
    waves: list[list[int]]
    results: dict[int, WorkerResultResponse]
    phase_metrics: dict[str, PhaseMetricsResponse]
    validation_errors: list[str]
    retry_count: int
    status: TaskStatus
    messages: list[str]


class StreamEvent(BaseModel):
    """SSE event payload."""
    type: str = Field(..., description="Event type: status_changed, message, worker_completed, task_completed, error")
    data: dict[str, Any] = Field(default_factory=dict)
