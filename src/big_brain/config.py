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
    """LLM model configuration (OpenRouter via LiteLLM)."""

    orchestrator: str = Field(
        default_factory=lambda: os.getenv(
            "ORCHESTRATOR_MODEL", "anthropic/claude-sonnet-4-20250514"
        ),
        description="Model for analyze / decompose / validate nodes",
    )
    worker_default: str = Field(
        default_factory=lambda: os.getenv(
            "WORKER_MODEL", "anthropic/claude-haiku-4-5-20241022"
        ),
        description="Default model for worker subtasks",
    )
    worker_cheap: str = Field(
        default_factory=lambda: os.getenv(
            "WORKER_CHEAP_MODEL", "deepseek/deepseek-chat"
        ),
        description="Cheap model for simple worker subtasks",
    )
    worker_large_ctx: str = Field(
        default_factory=lambda: os.getenv(
            "WORKER_LARGE_CTX_MODEL", "google/gemini-2.5-pro-preview-06-05"
        ),
        description="Large context model for big files",
    )
    base_url: str = Field(
        default_factory=lambda: os.getenv(
            "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
        ),
    )
    api_key: str = Field(
        default_factory=lambda: os.getenv("OPENROUTER_API_KEY", ""),
    )


class WorkerConfig(BaseModel):
    """Worker (OpenHands) execution settings."""

    max_steps: int = Field(
        default_factory=lambda: int(os.getenv("OPENHANDS_MAX_STEPS", "30")),
        description="Max OpenHands agent steps per subtask",
    )
    max_retries: int = Field(default=3, description="Max validation retries before failing")
    parallel_limit: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_PARALLEL_LIMIT", "4")),
        description="Max parallel workers per wave",
    )


class RouteLLMConfig(BaseModel):
    """RouteLLM auto-routing settings."""

    threshold: float = Field(
        default_factory=lambda: float(os.getenv("ROUTELLM_THRESHOLD", "0.5")),
        description="Routing threshold (0=always cheap, 1=always strong)",
    )
    strong_model: str = Field(
        default_factory=lambda: os.getenv(
            "ROUTELLM_STRONG_MODEL", "anthropic/claude-sonnet-4-20250514"
        ),
        description="Strong model for complex subtasks",
    )
    weak_model: str = Field(
        default_factory=lambda: os.getenv(
            "ROUTELLM_WEAK_MODEL", "deepseek/deepseek-chat"
        ),
        description="Weak (cheap) model for simple subtasks",
    )


class LiteLLMConfig(BaseModel):
    """LiteLLM unified LLM abstraction settings."""

    base_url: str | None = Field(
        default_factory=lambda: os.getenv("LITELLM_BASE_URL"),
        description="Custom LiteLLM proxy base URL (None = direct provider calls)",
    )
    drop_params: bool = Field(
        default=True,
        description="Drop unsupported params instead of erroring",
    )


class ApexConfig(BaseModel):
    """Root configuration for APEX orchestrator."""

    models: ModelConfig = Field(default_factory=ModelConfig)
    worker: WorkerConfig = Field(default_factory=WorkerConfig)
    routellm: RouteLLMConfig = Field(default_factory=RouteLLMConfig)
    litellm: LiteLLMConfig = Field(default_factory=LiteLLMConfig)

    qdrant_url: str = Field(
        default_factory=lambda: os.getenv("QDRANT_URL", "http://localhost:6333"),
    )
    mcp_server_url: str = Field(
        default_factory=lambda: os.getenv("MCP_SERVER_URL", "http://localhost:3000"),
    )
    workspace_root: str = Field(
        default_factory=lambda: os.getenv("WORKSPACE_ROOT", "/workspace"),
    )

    embedding_model: str = Field(
        default_factory=lambda: os.getenv(
            "EMBEDDING_MODEL", "all-MiniLM-L6-v2"
        ),
        description="Sentence-transformers model for RAG embeddings",
    )

    prompts_dir: Path = Field(default=PROMPTS_DIR)
    skills_dir: Path = Field(default=SKILLS_DIR)


# Singleton — import and use directly
config = ApexConfig()
