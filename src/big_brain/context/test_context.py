"""
Tests for Context Engine components.
"""

import asyncio
import pytest
from pathlib import Path

from .config import ContextConfig
from .engine import ContextEngine
from .indexer import CodebaseIndexer
from .rag import QdrantRAG
from .mcp_client import MCPClient


class TestContextConfig:
    """Test ContextConfig initialization."""
    
    def test_config_defaults(self) -> None:
        """Test default configuration values."""
        config = ContextConfig()
        assert config.qdrant_url == "http://localhost:6333"
        assert config.chunk_size == 1000
        assert config.overlap == 200
        assert config.workspace_root == "/workspace"
    
    def test_config_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Test configuration from environment variables."""
        monkeypatch.setenv("QDRANT_URL", "http://custom:6333")
        monkeypatch.setenv("CHUNK_SIZE", "2000")
        config = ContextConfig()
        assert config.qdrant_url == "http://custom:6333"
        assert config.chunk_size == 2000


class TestCodebaseIndexer:
    """Test CodebaseIndexer functionality."""
    
    @pytest.mark.asyncio
    async def test_chunk_text(self) -> None:
        """Test text chunking with overlap."""
        indexer = CodebaseIndexer("/workspace", None)
        text = "a" * 2500
        chunks = indexer._chunk_text(text, chunk_size=1000, overlap=200)
        
        assert len(chunks) > 1
        assert all(len(chunk) <= 1000 for chunk in chunks)
        # Check overlap
        assert chunks[0][-200:] == chunks[1][:200]
    
    def test_extract_python_symbols(self) -> None:
        """Test Python symbol extraction."""
        indexer = CodebaseIndexer("/workspace", None)
        code = """
class MyClass:
    def method(self):
        pass

def my_function():
    pass
"""
        symbols = indexer._extract_python_symbols(code)
        assert "MyClass" in symbols
        assert "method" in symbols
        assert "my_function" in symbols
    
    def test_extract_typescript_symbols(self) -> None:
        """Test TypeScript symbol extraction."""
        indexer = CodebaseIndexer("/workspace", None)
        code = """
export const MyComponent = () => <div>Hello</div>;
export type MyType = { name: string };
export interface MyInterface { id: number; }
"""
        symbols = indexer._extract_typescript_symbols(code)
        assert "MyComponent" in symbols
        assert "MyType" in symbols
        assert "MyInterface" in symbols
    
    def test_extract_markdown_sections(self) -> None:
        """Test Markdown section extraction."""
        indexer = CodebaseIndexer("/workspace", None)
        text = """
# Main Title

## Section 1
Content 1

## Section 2
Content 2

### Subsection 2.1
Content 2.1
"""
        sections = indexer._extract_markdown_sections(text)
        assert len(sections) >= 3
        assert any("Section 1" in s[0] for s in sections)
        assert any("Section 2" in s[0] for s in sections)


class TestContextEngine:
    """Test ContextEngine functionality."""
    
    @pytest.mark.asyncio
    async def test_engine_initialization(self) -> None:
        """Test ContextEngine initialization."""
        config = ContextConfig()
        engine = ContextEngine(config)
        
        assert engine.config == config
        assert engine.rag is not None
        assert engine.mcp_client is not None
        assert engine.indexer is not None
    
    @pytest.mark.asyncio
    async def test_search_returns_list(self) -> None:
        """Test that search returns a list."""
        config = ContextConfig()
        engine = ContextEngine(config)
        
        results = await engine.search("test query")
        assert isinstance(results, list)
    
    @pytest.mark.asyncio
    async def test_get_context_for_task_returns_dict(self) -> None:
        """Test that get_context_for_task returns a dict."""
        config = ContextConfig()
        engine = ContextEngine(config)
        
        context = await engine.get_context_for_task("add field to model")
        assert isinstance(context, dict)
        assert "task" in context
        assert "rag_results" in context


class TestMCPClient:
    """Test MCPClient functionality."""
    
    def test_mcp_client_initialization(self) -> None:
        """Test MCPClient initialization."""
        client = MCPClient("http://localhost:3000")
        assert client.url == "http://localhost:3000"
    
    @pytest.mark.asyncio
    async def test_mcp_client_graceful_degradation(self) -> None:
        """Test MCPClient graceful degradation on connection error."""
        client = MCPClient("http://invalid:9999")
        
        # Should not raise, but return empty result
        result = await client.call_tool("get_db_model", model="Test")
        assert isinstance(result, dict)


class TestQdrantRAG:
    """Test QdrantRAG functionality."""
    
    def test_qdrant_rag_initialization(self) -> None:
        """Test QdrantRAG initialization."""
        rag = QdrantRAG("http://localhost:6333", None)
        assert rag.url == "http://localhost:6333"
    
    @pytest.mark.asyncio
    async def test_qdrant_rag_graceful_degradation(self) -> None:
        """Test QdrantRAG graceful degradation on connection error."""
        rag = QdrantRAG("http://invalid:9999", None)
        
        # Should not raise, but return empty result
        result = await rag.search("test", "code", limit=5)
        assert isinstance(result, list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
