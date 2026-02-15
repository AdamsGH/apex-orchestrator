"""Tests for search metrics collection."""

import pytest
from datetime import datetime
from unittest.mock import MagicMock, patch


@pytest.mark.asyncio
async def test_get_search_metrics_aggregates():
    """Test that get_search_metrics returns aggregated statistics."""
    from big_brain.context.engine import ContextEngine, SearchMetrics
    from big_brain.context.config import ContextConfig

    config = MagicMock(spec=ContextConfig)
    config.qdrant_url = "http://localhost:6333"
    config.qdrant_api_key = None
    config.workspace_root = "/test"
    config.mcp_server_url = "http://localhost:7351"
    config.chunk_size = 1000
    config.overlap = 200

    engine = ContextEngine(config)

    # Manually add some test metrics
    engine._search_metrics = [
        SearchMetrics(query="test1", code_count=3, docs_count=2, total_count=5, avg_score=0.85),
        SearchMetrics(query="test2", code_count=2, docs_count=3, total_count=5, avg_score=0.88),
        SearchMetrics(query="test3", code_count=5, docs_count=0, total_count=5, avg_score=0.72),
    ]

    metrics = engine.get_search_metrics()

    # Should have aggregated stats
    assert metrics["total_searches"] == 3
    assert metrics["avg_relevance_score"] == pytest.approx((0.85 + 0.88 + 0.72) / 3, 0.01)
    assert metrics["zero_results_rate"] == 0.0
    assert len(metrics["recent_queries"]) == 3


@pytest.mark.asyncio
async def test_get_search_metrics_zero_results_rate():
    """Test zero results rate calculation."""
    from big_brain.context.engine import ContextEngine, SearchMetrics
    from big_brain.context.config import ContextConfig

    config = MagicMock(spec=ContextConfig)
    config.qdrant_url = "http://localhost:6333"
    config.qdrant_api_key = None
    config.workspace_root = "/test"
    config.mcp_server_url = "http://localhost:7351"
    config.chunk_size = 1000
    config.overlap = 200

    engine = ContextEngine(config)

    # Add metrics with some zero results
    engine._search_metrics = [
        SearchMetrics(query="found1", code_count=2, docs_count=3, total_count=5, avg_score=0.85),
        SearchMetrics(query="notfound", code_count=0, docs_count=0, total_count=0, avg_score=0.0),
        SearchMetrics(query="found2", code_count=5, docs_count=0, total_count=5, avg_score=0.72),
    ]

    metrics = engine.get_search_metrics()

    # 1 out of 3 searches returned 0 results = 33.3%
    assert metrics["zero_results_rate"] == pytest.approx(0.333, 0.01)
