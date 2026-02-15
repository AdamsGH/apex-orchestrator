"""Integration tests for RAG API endpoints."""

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient, ASGITransport


@pytest_asyncio.fixture
async def client():
    """Create async HTTP client for testing."""
    from big_brain.api.app import app
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_rag_stats_endpoint_includes_search_metrics(client: AsyncClient):
    """Test that /rag/stats includes search metrics."""
    with patch('big_brain.api.routes.rag.config') as mock_config:
        mock_config.qdrant_url = "http://localhost:6333"
        mock_config.embedding_model = "all-MiniLM-L6-v2"

        with patch('big_brain.api.routes.rag.QdrantRAG') as MockRAG:
            # Mock Qdrant client responses
            mock_rag_instance = AsyncMock()
            MockRAG.return_value = mock_rag_instance

            # Mock collection info
            mock_code_info = MagicMock()
            mock_code_info.points_count = 1809
            mock_code_info.indexed_vectors_count = 1809
            mock_code_info.status = "green"

            mock_docs_info = MagicMock()
            mock_docs_info.points_count = 1243
            mock_docs_info.indexed_vectors_count = 1243
            mock_docs_info.status = "green"

            # Mock client property and methods
            mock_rag_instance.client = MagicMock()
            mock_rag_instance.client.get_collection = AsyncMock(side_effect=[
                mock_code_info,
                mock_docs_info,
            ])

            response = await client.get("/rag/stats")

            assert response.status_code == 200
            data = response.json()

            # Verify collections data
            assert "collections" in data
            assert "code" in data["collections"]
            assert "docs" in data["collections"]
            assert "history" not in data["collections"]  # Removed

            # Verify search metrics
            assert "search_metrics" in data
            assert "avg_relevance_score" in data["search_metrics"]
            assert "zero_results_rate" in data["search_metrics"]
            assert "recent_queries" in data["search_metrics"]
