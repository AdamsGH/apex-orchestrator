"""APEX API Pydantic models."""
from __future__ import annotations

from enum import Enum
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
    status: Optional[str] = None  # For ReviewPanel
    subtasks: Optional[list[SubTaskResponse]] = None  # For ReviewPanel
    waves: Optional[list[list[int]]] = None  # For ReviewPanel


class TaskCreate(BaseModel):
    """Request model for creating a new task."""
    description: str = Field(..., min_length=1, description="Task description in natural language")
    require_review: Optional[bool] = Field(
        None,
        description="Override global review mode for this task. True=always review, False=auto-approve, None=use global config"
    )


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


# Git Management Models

class GitFileChangeResponse(BaseModel):
    """Response model for a single changed file."""
    path: str = Field(..., description="Relative path to file from workspace root")
    status: str = Field(..., description="File status: modified, added, deleted, renamed")
    additions: int = Field(default=0, description="Number of lines added")
    deletions: int = Field(default=0, description="Number of lines deleted")
    binary: bool = Field(default=False, description="Whether file is binary")
    old_path: Optional[str] = Field(None, description="Original path for renamed files")


class GitStatusResponse(BaseModel):
    """Response model for git status."""
    current_branch: str = Field(..., description="Current git branch name")
    changed_files: list[GitFileChangeResponse] = Field(default_factory=list, description="List of changed files with stats")
    staged_files: list[str] = Field(default_factory=list, description="List of staged file paths")
    unstaged_files: list[str] = Field(default_factory=list, description="List of unstaged file paths")
    untracked_files: list[str] = Field(default_factory=list, description="List of untracked file paths")
    ahead: int = Field(default=0, description="Number of commits ahead of remote")
    behind: int = Field(default=0, description="Number of commits behind remote")


class GitDiffResponse(BaseModel):
    """Response model for file diff."""
    file_path: str = Field(..., description="Relative path to file")
    diff: str = Field(..., description="Unified diff output")
    old_content: Optional[str] = Field(None, description="Full old file content")
    new_content: Optional[str] = Field(None, description="Full new file content")
    additions: int = Field(default=0, description="Number of lines added")
    deletions: int = Field(default=0, description="Number of lines deleted")


class GitBranchResponse(BaseModel):
    """Response model for a git branch."""
    name: str = Field(..., description="Branch name")
    current: bool = Field(..., description="Whether this is the current branch")
    commit_hash: str = Field(..., description="Short commit hash")
    commit_message: str = Field(..., description="Latest commit message")
    commit_date: str = Field(..., description="Latest commit date (ISO format)")
    author: str = Field(..., description="Latest commit author")
    is_apex_branch: bool = Field(..., description="Whether branch starts with 'apex/'")


class GitCommitResponse(BaseModel):
    """Response model for a git commit."""
    hash: str = Field(..., description="Full commit hash")
    short_hash: str = Field(..., description="Short commit hash (7 chars)")
    message: str = Field(..., description="Commit message")
    author: str = Field(..., description="Commit author")
    date: str = Field(..., description="Commit date (ISO format)")
    files_changed: int = Field(default=0, description="Number of files changed")
    insertions: int = Field(default=0, description="Number of insertions")
    deletions: int = Field(default=0, description="Number of deletions")


class GitStashEntry(BaseModel):
    """Response model for git stash entry."""
    index: int = Field(..., description="Stash index (0 is most recent)")
    name: str = Field(..., description="Stash reference name (e.g. stash@{0})")
    message: str = Field(..., description="Stash message")
    branch: str = Field(..., description="Branch where stash was created")
    date: str = Field(..., description="Stash creation date")


# Review/Edit Models

class SubTaskUpdateRequest(BaseModel):
    """Request to update a single subtask during review."""
    description: Optional[str] = Field(None, max_length=5000, description="Updated task description")
    files: Optional[list[str]] = Field(None, description="Updated list of files to modify")
    read_files: Optional[list[str]] = Field(None, description="Updated list of files to read for context")
    depends_on: Optional[list[int]] = Field(None, description="Updated list of dependency subtask IDs")
    model: Optional[str] = Field(None, pattern="^(sonnet|haiku|cheap|large)$", description="LLM model to use")


class SubTaskCreateRequest(BaseModel):
    """Request to create a new subtask during review."""
    description: str = Field(..., min_length=1, max_length=5000, description="Task description")
    files: list[str] = Field(default_factory=list, description="Files to modify")
    read_files: list[str] = Field(default_factory=list, description="Files to read for context")
    depends_on: list[int] = Field(default_factory=list, description="Dependency subtask IDs")
    model: str = Field(default="haiku", pattern="^(sonnet|haiku|cheap|large)$", description="LLM model to use")


class WavesUpdateRequest(BaseModel):
    """Request to update wave assignments during review."""
    waves: list[list[int]] = Field(..., description="New wave structure - list of waves, each containing subtask IDs")


class ReviewDecisionRequest(BaseModel):
    """Request to approve or reject decomposition plan."""
    approved: bool = Field(..., description="True to approve and continue execution, False to reject")
    reason: Optional[str] = Field(None, max_length=1000, description="Optional reason for rejection or modifications")


# AI Suggestions Models

class SuggestionType(str, Enum):
    """Types of AI suggestions for plan optimization."""
    FIX_DEPS = "fix_deps"
    OPTIMIZE_WAVES = "optimize_waves"
    SPLIT_SUBTASK = "split_subtask"
    MERGE_SUBTASKS = "merge_subtasks"


class SuggestionRequest(BaseModel):
    """Request model for generating AI suggestions."""
    types: list[SuggestionType] = Field(
        default_factory=lambda: list(SuggestionType),
        description="Which suggestion types to generate"
    )


class SuggestedChanges(BaseModel):
    """Changes suggested by AI for plan optimization."""
    subtask_updates: list[SubTaskUpdateRequest] = Field(default_factory=list, description="Subtasks to update")
    new_subtasks: list[SubTaskCreateRequest] = Field(default_factory=list, description="New subtasks to create")
    delete_subtask_ids: list[int] = Field(default_factory=list, description="Subtask IDs to delete")
    new_waves: Optional[list[list[int]]] = Field(None, description="New wave structure if reorganizing")


class Suggestion(BaseModel):
    """A single AI suggestion for plan optimization."""
    type: SuggestionType = Field(..., description="Type of suggestion")
    description: str = Field(..., description="Human-readable description of the suggestion")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score 0.0-1.0")
    changes: SuggestedChanges = Field(..., description="Specific changes to apply")


class SuggestionsResponse(BaseModel):
    """Response containing AI suggestions for plan optimization."""
    suggestions: list[Suggestion] = Field(..., description="List of suggestions")
    current_score: float = Field(..., ge=0.0, le=1.0, description="Current parallelism score 0-1")
    optimized_score: float = Field(..., ge=0.0, le=1.0, description="Score after applying all suggestions")
