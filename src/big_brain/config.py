"""APEX configuration — models, paths, keys."""
from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field


# Resolve paths relative to this file
_PACKAGE_DIR = Path(__file__).parent
PROMPTS_DIR = _PACKAGE_DIR / "prompts"
SKILLS_DIR = _PACKAGE_DIR / "skills"


class ModelConfig(BaseModel):
    """LLM model configuration (via Bifrost gateway / OpenRouter).

    Model IDs use the Bifrost/OpenRouter format: 'openrouter/provider/model-name'.
    These are read from environment variables, with sensible defaults.
    """

    orchestrator: str = Field(
        default_factory=lambda: os.getenv(
            "ORCHESTRATOR_MODEL", "openrouter/anthropic/claude-sonnet-4.5"
        ),
        description="Model for analyze / decompose / validate nodes",
    )
    worker_default: str = Field(
        default_factory=lambda: os.getenv(
            "WORKER_MODEL", "openrouter/anthropic/claude-sonnet-4.5"
        ),
        description="Default model for worker subtasks",
    )
    worker_cheap: str = Field(
        default_factory=lambda: os.getenv(
            "WORKER_CHEAP_MODEL", "openrouter/anthropic/claude-haiku-4.5"
        ),
        description="Cheap model for simple worker subtasks",
    )
    worker_large_ctx: str = Field(
        default_factory=lambda: os.getenv(
            "WORKER_LARGE_CTX_MODEL", "openrouter/google/gemini-3-flash-preview"
        ),
        description="Large context model for big files",
    )
    base_url: str = Field(
        default_factory=lambda: os.getenv(
            "BIFROST_URL",
            os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        ),
    )
    api_key: str = Field(
        default_factory=lambda: os.getenv("OPENROUTER_API_KEY", ""),
    )


class WorkerConfig(BaseModel):
    """Worker execution settings."""

    max_retries: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_MAX_RETRIES", "3")),
        description="Max validation retries before failing",
    )
    parallel_limit: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_PARALLEL_LIMIT", "4")),
        description="Max parallel workers per wave",
    )
    max_output_tokens: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_MAX_OUTPUT_TOKENS", "8000")),
        description="Max output tokens per LLM call",
    )
    timeout: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_TIMEOUT", "600")),
        description="Timeout in seconds per LLM call",
    )
    max_iteration: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_MAX_ITERATION", "3")),
        description="Max iterations per worker run",
    )


class RouteLLMConfig(BaseModel):
    """RouteLLM auto-routing settings."""

    threshold: float = Field(
        default_factory=lambda: float(os.getenv("ROUTELLM_THRESHOLD", "0.5")),
        description="Routing threshold (0=always cheap, 1=always strong)",
    )
    strong_model: str = Field(
        default_factory=lambda: os.getenv(
            "ROUTELLM_STRONG_MODEL", "openrouter/anthropic/claude-sonnet-4.5"
        ),
        description="Strong model for complex subtasks",
    )
    weak_model: str = Field(
        default_factory=lambda: os.getenv(
            "ROUTELLM_WEAK_MODEL", "openrouter/anthropic/claude-haiku-4.5"
        ),
        description="Weak (cheap) model for simple subtasks",
    )


class MCPConfig(BaseModel):
    """MCP client configuration."""

    timeout: float = Field(
        default_factory=lambda: float(os.getenv("MCP_TIMEOUT", "30.0")),
        description="MCP client request timeout in seconds",
    )
    max_retries: int = Field(
        default_factory=lambda: int(os.getenv("MCP_MAX_RETRIES", "3")),
        description="Max retries for MCP requests",
    )


class ValidationConfig(BaseModel):
    """Validation node configuration."""

    max_tokens: int = Field(
        default_factory=lambda: int(os.getenv("VALIDATION_MAX_TOKENS", "1000")),
        description="Max tokens for validation LLM calls",
    )
    timeout: int = Field(
        default_factory=lambda: int(os.getenv("VALIDATION_TIMEOUT", "120")),
        description="Timeout in seconds for validation",
    )


class DecomposeConfig(BaseModel):
    """Decompose node configuration."""

    timeout: int = Field(
        default_factory=lambda: int(os.getenv("DECOMPOSE_TIMEOUT", "180")),
        description="Timeout in seconds for decomposition",
    )


class SuggestionConfig(BaseModel):
    """AI suggestion generation configuration."""

    model: str = Field(
        default_factory=lambda: os.getenv(
            "SUGGESTION_MODEL", "openrouter/anthropic/claude-haiku-4.5"
        ),
        description="Model for generating AI suggestions (fast, cheap)",
    )
    temperature: float = Field(
        default_factory=lambda: float(os.getenv("SUGGESTION_TEMPERATURE", "0.3")),
        description="Temperature for suggestion generation",
    )


class ApexConfig(BaseModel):
    """Root configuration for APEX orchestrator."""

    models: ModelConfig = Field(default_factory=ModelConfig)
    worker: WorkerConfig = Field(default_factory=WorkerConfig)
    routellm: RouteLLMConfig = Field(default_factory=RouteLLMConfig)
    mcp: MCPConfig = Field(default_factory=MCPConfig)
    validation: ValidationConfig = Field(default_factory=ValidationConfig)
    decompose: DecomposeConfig = Field(default_factory=DecomposeConfig)
    suggestion: SuggestionConfig = Field(default_factory=SuggestionConfig)

    enable_review_mode: bool = Field(
        default_factory=lambda: os.getenv("ENABLE_REVIEW_MODE", "true").lower() == "true",
        description="Enable review mode (pause after decompose for approval). Can be overridden per task.",
    )

    qdrant_url: str = Field(
        default_factory=lambda: os.getenv("QDRANT_URL", "http://localhost:6333"),
    )
    mcp_server_url: str = Field(
        default_factory=lambda: os.getenv("MCP_SERVER_URL", "http://localhost:3000"),
    )
    workspace_root: str = Field(
        default_factory=lambda: os.getenv("WORKSPACE_ROOT", "/workspace"),
    )

    # Git configuration
    git_user_name: str = Field(
        default_factory=lambda: os.getenv("APEX_GIT_USER_NAME", "APEX Orchestrator"),
        description="Git user name for commits",
    )
    git_user_email: str = Field(
        default_factory=lambda: os.getenv("APEX_GIT_USER_EMAIL", "apex@orchestrator.local"),
        description="Git user email for commits",
    )

    embedding_model: str = Field(
        default_factory=lambda: os.getenv(
            "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
        ),
        description="FastEmbed model for RAG embeddings (384 dimensions)",
    )

    checkpointer_db_path: str = Field(
        default_factory=lambda: os.getenv(
            "CHECKPOINTER_DB_PATH", "/data/checkpointer.db"
        ),
        description="SQLite database path for persistent checkpointer",
    )

    prompts_dir: Path = Field(default=PROMPTS_DIR)
    skills_dir: Path = Field(default=SKILLS_DIR)


# Singleton — import and use directly
config = ApexConfig()
