"""Tests for hybrid search functionality."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_hybrid_search_merges_results():
    """Test that hybrid_search merges code and docs results."""
    from big_brain.context.engine import ContextEngine
    from big_brain.context.config import ContextConfig

    config = MagicMock(spec=ContextConfig)
    config.qdrant_url = "http://localhost:6333"
    config.qdrant_api_key = None
    config.workspace_root = "/test"
    config.mcp_server_url = "http://localhost:7351"
    config.chunk_size = 1000
    config.overlap = 200

    engine = ContextEngine(config)

    # Mock RAG search results
    code_results = [
        {"id": "1", "text": "def foo():", "file": "foo.py", "score": 0.95},
        {"id": "2", "text": "def bar():", "file": "bar.py", "score": 0.85},
    ]
    docs_results = [
        {"id": "3", "text": "# API docs", "file": "api.md", "score": 0.88},
    ]

    with patch.object(engine.rag, 'search_text') as mock_search:
        # First call returns code results, second returns docs
        mock_search.side_effect = [code_results, docs_results]

        results = await engine.hybrid_search("test query", limit=5)

        # Should merge and sort by score
        assert len(results) == 3
        assert results[0]["score"] == 0.95  # Code (0.95)
        assert results[1]["score"] == 0.88  # Docs (0.88)
        assert results[2]["score"] == 0.85  # Code (0.85)

        # Verify sources are tracked
        assert results[0]["source"] == "code"
        assert results[1]["source"] == "docs"
        assert results[2]["source"] == "code"


@pytest.mark.asyncio
async def test_hybrid_search_respects_limit():
    """Test that hybrid_search respects the limit parameter."""
    from big_brain.context.engine import ContextEngine
    from big_brain.context.config import ContextConfig

    config = MagicMock(spec=ContextConfig)
    config.qdrant_url = "http://localhost:6333"
    config.qdrant_api_key = None
    config.workspace_root = "/test"
    config.mcp_server_url = "http://localhost:7351"
    config.chunk_size = 1000
    config.overlap = 200

    engine = ContextEngine(config)

    code_results = [
        {"id": f"c{i}", "text": f"code {i}", "file": f"f{i}.py", "score": 0.9 - i*0.05}
        for i in range(5)
    ]
    docs_results = [
        {"id": f"d{i}", "text": f"doc {i}", "file": f"d{i}.md", "score": 0.85 - i*0.05}
        for i in range(5)
    ]

    with patch.object(engine.rag, 'search_text') as mock_search:
        mock_search.side_effect = [code_results, docs_results]

        results = await engine.hybrid_search("test", limit=3)

        # Should return only 3 results
        assert len(results) == 3
        # Should be sorted by score descending
        assert results[0]["score"] >= results[1]["score"] >= results[2]["score"]
