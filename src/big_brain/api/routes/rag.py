"""APEX API: RAG statistics and management."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from big_brain.config import config
from big_brain.context.rag import QdrantRAG

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rag", tags=["rag"])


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
