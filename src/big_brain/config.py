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
    recursion_limit: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_RECURSION_LIMIT", "15")),
        description="Agent recursion limit",
    )
    file_read_max_chars: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_FILE_READ_MAX_CHARS", "8000")),
        description="Max characters to read from a file",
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


class ContextOptimizationConfig(BaseModel):
    """Context optimization settings."""

    # RAG
    rag_limit: int = Field(
        default_factory=lambda: int(os.getenv("CONTEXT_RAG_LIMIT", "10")),
        description="Max RAG results to include",
    )
    rag_truncate_chars: int = Field(
        default_factory=lambda: int(os.getenv("CONTEXT_RAG_TRUNCATE_CHARS", "500")),
        description="Truncate RAG results to this many chars",
    )
    rag_cache_ttl: int = Field(
        default_factory=lambda: int(os.getenv("CONTEXT_RAG_CACHE_TTL", "3600")),
        description="RAG cache TTL in seconds",
    )

    # Worker Context
    worker_max_tokens: int = Field(
        default_factory=lambda: int(os.getenv("CONTEXT_WORKER_MAX_TOKENS", "4000")),
        description="Max tokens for worker context",
    )
    worker_cache_ttl: int = Field(
        default_factory=lambda: int(os.getenv("CONTEXT_WORKER_CACHE_TTL", "1800")),
        description="Worker context cache TTL in seconds",
    )

    # MCP
    mcp_timeout: float = Field(
        default_factory=lambda: float(os.getenv("CONTEXT_MCP_TIMEOUT", "30.0")),
        description="MCP request timeout in seconds",
    )
    mcp_max_retries: int = Field(
        default_factory=lambda: int(os.getenv("CONTEXT_MCP_MAX_RETRIES", "3")),
        description="Max MCP request retries",
    )
    mcp_cache_enabled: bool = Field(
        default_factory=lambda: os.getenv("CONTEXT_MCP_CACHE_ENABLED", "true").lower() == "true",
        description="Enable MCP result caching",
    )


class CacheConfig(BaseModel):
    """LiteLLM semantic cache settings (Qdrant backend)."""

    enabled: bool = Field(
        default_factory=lambda: os.getenv("CACHE_ENABLED", "false").lower() == "true",
        description="Enable LiteLLM semantic cache",
    )
    similarity_threshold: float = Field(
        default_factory=lambda: float(os.getenv("CACHE_SIMILARITY_THRESHOLD", "0.85")),
        description="Similarity threshold for cache hits (0=none, 1=exact)",
    )
    collection_name: str = Field(
        default_factory=lambda: os.getenv("CACHE_COLLECTION_NAME", "litellm_cache"),
        description="Qdrant collection name for cache (separate from RAG)",
    )
    ttl: int = Field(
        default_factory=lambda: int(os.getenv("CACHE_TTL", "3600")),
        description="Cache TTL in seconds",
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

    # Context Optimization
    context_optimization: ContextOptimizationConfig = Field(default_factory=ContextOptimizationConfig)
    cache: CacheConfig = Field(default_factory=CacheConfig)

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
