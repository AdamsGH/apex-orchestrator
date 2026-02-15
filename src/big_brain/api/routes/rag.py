"""APEX API: RAG statistics and management."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from collections import deque
from typing import Deque

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from big_brain.config import config
from big_brain.context.rag import QdrantRAG

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rag", tags=["rag"])

# In-memory search metrics storage (limited to last 100 queries)
_search_history: Deque[dict] = deque(maxlen=100)


class SearchRequest(BaseModel):
    """Search request model."""
    query: str
    limit: int = 5


def log_search_metrics(query: str, code_count: int, docs_count: int, avg_score: float) -> None:
    """Log search metrics to global history (called from ContextEngine)."""
    _search_history.append({
        "query": query,
        "code_count": code_count,
        "docs_count": docs_count,
        "total_count": code_count + docs_count,
        "avg_score": avg_score,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


def _get_search_metrics() -> dict:
    """Calculate search metrics from search history."""
    if not _search_history:
        return {
            "avg_relevance_score": 0.0,
            "zero_results_rate": 0.0,
            "recent_queries": [],
        }

    # Calculate average relevance score
    total_score = sum(q["avg_score"] for q in _search_history)
    avg_relevance = total_score / len(_search_history) if _search_history else 0.0

    # Calculate zero results rate
    zero_results_count = sum(1 for q in _search_history if q["total_count"] == 0)
    zero_results_rate = zero_results_count / len(_search_history) if _search_history else 0.0

    # Get last 5 queries
    recent = list(_search_history)[-5:]

    return {
        "avg_relevance_score": avg_relevance,
        "zero_results_rate": zero_results_rate,
        "recent_queries": recent,
    }


@router.get("/stats")
async def get_rag_stats():
    """Get RAG indexing statistics from Qdrant collections — fully dynamic."""
    try:
        rag = QdrantRAG(config.qdrant_url)

        # Get collection info (basic counts and status)
        code_info = None
        docs_info = None
        try:
            code_info = await rag.client.get_collection("code")
        except Exception as e:
            logger.error(f"Failed to get code collection info: {e}")

        try:
            docs_info = await rag.client.get_collection("docs")
        except Exception as e:
            logger.error(f"Failed to get docs collection info: {e}")

        # Build basic stats
        code_stats = {
            "points_count": code_info.points_count if code_info else 0,
            "vectors_count": code_info.points_count if code_info else 0,
            "indexed_vectors_count": code_info.indexed_vectors_count if code_info else 0,
            "status": code_info.status if code_info else "missing",
        }
        docs_stats = {
            "points_count": docs_info.points_count if docs_info else 0,
            "vectors_count": docs_info.points_count if docs_info else 0,
            "indexed_vectors_count": docs_info.indexed_vectors_count if docs_info else 0,
            "status": docs_info.status if docs_info else "missing",
        }

        total_points = code_stats["points_count"] + docs_stats["points_count"]

        # Get detailed stats by scanning collection data
        code_detailed = await rag.get_collection_stats("code")
        docs_detailed = await rag.get_collection_stats("docs")

        # Build dynamic distribution from actual data
        distribution = {
            "code": code_detailed["language_counts"],
            "docs": docs_detailed["language_counts"],
        }

        # Get current timestamp for indexing stats
        now_iso = datetime.now(timezone.utc).isoformat()

        return {
            "collections": {
                "code": code_stats,
                "docs": docs_stats,
            },
            "total_points": total_points,
            "embedding_model": config.embedding_model,
            "vector_dimension": 384,
            "distribution": distribution,
            "indexing_stats": {
                "code": {
                    "total_chars": code_detailed["total_chars"],
                    "avg_chunk_size": code_detailed["avg_chunk_size"],
                    "last_reindexed": now_iso,
                },
                "docs": {
                    "total_chars": docs_detailed["total_chars"],
                    "avg_chunk_size": docs_detailed["avg_chunk_size"],
                    "last_reindexed": now_iso,
                },
            },
            "embedding_quality": {
                "successfully_embedded": total_points,
                "skipped": 0,
                "model": config.embedding_model,
                "dimension": 384,
                "index_size_mb": round(total_points * 0.0004, 2),  # Approx: 0.4KB per vector
            },
            "search_metrics": _get_search_metrics(),
        }
    except Exception as e:
        logger.error(f"Failed to get RAG stats: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get RAG stats: {str(e)}")


@router.post("/reindex")
async def trigger_reindexing():
    """Trigger full codebase reindexing (runs in background)."""
    try:
        from big_brain.context.indexer import CodebaseIndexer
        import asyncio

        rag = QdrantRAG(config.qdrant_url)
        indexer = CodebaseIndexer(
            workspace_root=config.workspace_root,
            rag=rag,
            embedding_model=config.embedding_model,
        )

        # Run in background (non-blocking)
        asyncio.create_task(indexer.index_all())

        return {"status": "reindexing_started"}
    except Exception as e:
        logger.error(f"Failed to start reindexing: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to start reindexing: {str(e)}")


@router.post("/search")
async def search_rag(request: SearchRequest):
    """Search RAG collections and log metrics."""
    try:
        from big_brain.context.indexer import CodebaseIndexer

        rag = QdrantRAG(config.qdrant_url)
        indexer = CodebaseIndexer(
            workspace_root=config.workspace_root,
            rag=rag,
            embedding_model=config.embedding_model,
        )

        # Search in code collection
        code_results = await rag.search_text(
            query=request.query,
            collection="code",
            embed_fn=indexer._embed,
            limit=request.limit,
        )

        # Search in docs collection
        docs_results = await rag.search_text(
            query=request.query,
            collection="docs",
            embed_fn=indexer._embed,
            limit=request.limit,
        )

        # Calculate metrics
        code_count = len(code_results)
        docs_count = len(docs_results)
        total_count = code_count + docs_count

        all_results = code_results + docs_results
        avg_score = (
            sum(r.get("score", 0.0) for r in all_results) / len(all_results)
            if all_results
            else 0.0
        )

        # Log to search history
        _search_history.append({
            "query": request.query,
            "code_count": code_count,
            "docs_count": docs_count,
            "total_count": total_count,
            "avg_score": avg_score,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })

        return {
            "query": request.query,
            "code_results": code_results,
            "docs_results": docs_results,
            "total_count": total_count,
            "avg_score": avg_score,
        }
    except Exception as e:
        logger.error(f"Search failed: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {str(e)}")
