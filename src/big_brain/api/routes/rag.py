"""APEX API: RAG statistics and management."""
from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException

from big_brain.config import config
from big_brain.context.rag import QdrantRAG

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/rag", tags=["rag"])


@router.get("/stats")
async def get_rag_stats():
    """Get RAG indexing statistics from Qdrant collections."""
    try:
        rag = QdrantRAG(config.qdrant_url)

        # Get collection info from Qdrant
        try:
            code_info = await rag.client.get_collection("code")
            code_stats = {
                "points_count": code_info.points_count,
                "vectors_count": code_info.points_count,  # Use points_count as vectors_count
                "indexed_vectors_count": code_info.indexed_vectors_count,
                "status": code_info.status,
            }
        except Exception as e:
            logger.error(f"Failed to get code collection stats: {e}")
            code_stats = {"points_count": 0, "vectors_count": 0, "indexed_vectors_count": 0, "status": "missing"}

        try:
            docs_info = await rag.client.get_collection("docs")
            docs_stats = {
                "points_count": docs_info.points_count,
                "vectors_count": docs_info.points_count,  # Use points_count as vectors_count
                "indexed_vectors_count": docs_info.indexed_vectors_count,
                "status": docs_info.status,
            }
        except Exception as e:
            logger.error(f"Failed to get docs collection stats: {e}")
            docs_stats = {"points_count": 0, "vectors_count": 0, "indexed_vectors_count": 0, "status": "missing"}

        try:
            history_info = await rag.client.get_collection("history")
            history_stats = {
                "points_count": history_info.points_count,
                "vectors_count": history_info.points_count,  # Use points_count as vectors_count
                "indexed_vectors_count": history_info.indexed_vectors_count,
                "status": history_info.status,
            }
        except Exception as e:
            logger.error(f"Failed to get history collection stats: {e}")
            history_stats = {"points_count": 0, "vectors_count": 0, "indexed_vectors_count": 0, "status": "missing"}

        total_points = (
            code_stats["points_count"] +
            docs_stats["points_count"] +
            history_stats["points_count"]
        )

        return {
            "collections": {
                "code": code_stats,
                "docs": docs_stats,
                "history": history_stats,
            },
            "total_points": total_points,
            "embedding_model": config.embedding_model,
            "vector_dimension": 384,  # all-MiniLM-L6-v2 dimension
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
