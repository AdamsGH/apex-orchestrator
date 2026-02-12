"""Configuration for Context Engine."""

import os
from pydantic import BaseModel, Field


class ContextConfig(BaseModel):
    """Configuration for Context Engine.
    
    Attributes:
        qdrant_url: URL of Qdrant vector database
        qdrant_api_key: Optional API key for Qdrant authentication
        chunk_size: Size of text chunks for indexing
        overlap: Overlap between chunks
        workspace_root: Root directory of the workspace
        mcp_server_url: URL of MCP server
    """
    
    qdrant_url: str = Field(
        default_factory=lambda: os.getenv("QDRANT_URL", "http://localhost:6333"),
        description="Qdrant vector database URL"
    )
    qdrant_api_key: str | None = Field(
        default_factory=lambda: os.getenv("QDRANT_API_KEY"),
        description="Qdrant API key for authentication"
    )
    chunk_size: int = Field(
        default_factory=lambda: int(os.getenv("CHUNK_SIZE", "1000")),
        description="Size of text chunks for indexing"
    )
    overlap: int = Field(
        default_factory=lambda: int(os.getenv("CHUNK_OVERLAP", "200")),
        description="Overlap between chunks"
    )
    workspace_root: str = Field(
        default_factory=lambda: os.getenv("WORKSPACE_ROOT", "/workspace"),
        description="Root directory of the workspace"
    )
    mcp_server_url: str = Field(
        default_factory=lambda: os.getenv("MCP_SERVER_URL", "http://localhost:3000"),
        description="MCP server URL"
    )
    
    class Config:
        """Pydantic config."""
        frozen = False
