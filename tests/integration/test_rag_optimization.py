"""Integration tests for RAG optimization."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_rag_optimization_full_workflow():
    """Test complete RAG optimization workflow."""
    from big_brain.context.engine import ContextEngine, SearchMetrics
    from big_brain.context.config import ContextConfig

    # Setup
    config = MagicMock(spec=ContextConfig)
    config.qdrant_url = "http://localhost:6333"
    config.qdrant_api_key = None
    config.workspace_root = "/test"
    config.mcp_server_url = "http://localhost:7351"
    config.chunk_size = 1000
    config.overlap = 200

    engine = ContextEngine(config)

    # Mock search results
    code_results = [
        {"id": "1", "text": "def foo():", "file": "foo.py", "score": 0.95},
        {"id": "2", "text": "def bar():", "file": "bar.py", "score": 0.75},
    ]
    docs_results = [
        {"id": "3", "text": "# API docs", "file": "api.md", "score": 0.88},
    ]

    with patch.object(engine.rag, 'search_text') as mock_search:
        # Test 1: Hybrid search returns merged results
        mock_search.side_effect = [code_results, docs_results]
        results = await engine.hybrid_search("test query", limit=5)

        assert len(results) == 3
        assert results[0]["score"] == 0.95  # Code (0.95)
        assert results[1]["score"] == 0.88  # Docs (0.88)
        assert results[0]["source"] == "code"
        assert results[1]["source"] == "docs"

        # Test 2: Metrics are collected
        metrics = engine.get_search_metrics()
        assert metrics["total_searches"] == 1
        assert metrics["avg_relevance_score"] > 0
        assert metrics["zero_results_rate"] == 0.0
        assert len(metrics["recent_queries"]) == 1

        # Test 3: Second query uses cache
        cached_results = await engine.hybrid_search("test query", limit=5)
        assert len(cached_results) == 3
        # Metrics should still be 1 (cache hit doesn't increment)

        # Test 4: Zero results query updates metrics
        mock_search.side_effect = [[], []]
        zero_results = await engine.hybrid_search("nonexistent", limit=5)
        assert len(zero_results) == 0

        metrics = engine.get_search_metrics()
        assert metrics["total_searches"] == 2
        assert metrics["zero_results_rate"] == 0.5  # 1 out of 2 queries


@pytest.mark.asyncio
async def test_history_collection_removed():
    """Test that history collection is not created or used."""
    from big_brain.context.rag import ALL_COLLECTIONS, COLLECTION_CODE, COLLECTION_DOCS

    # Verify history constant doesn't exist
    assert not hasattr(__import__('big_brain.context.rag'), 'COLLECTION_HISTORY')

    # Verify history not in collections dict
    assert "history" not in ALL_COLLECTIONS
    assert COLLECTION_CODE in ALL_COLLECTIONS
    assert COLLECTION_DOCS in ALL_COLLECTIONS
    assert len(ALL_COLLECTIONS) == 2
