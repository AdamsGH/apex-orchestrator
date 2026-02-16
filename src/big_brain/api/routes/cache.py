"""Cache statistics API endpoint."""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime
from typing import Any

from fastapi import APIRouter

from big_brain.config import config

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cache", tags=["cache"])

# In-memory tracking (same pattern as rag.py search metrics)
_cache_events: deque[dict[str, Any]] = deque(maxlen=100)
_cache_hits = 0
_cache_misses = 0


def record_cache_event(*, hit: bool, phase: str, model: str, tokens_saved: int = 0) -> None:
    """Record a cache hit or miss event. Called from decompose/worker nodes."""
    global _cache_hits, _cache_misses

    if hit:
        _cache_hits += 1
    else:
        _cache_misses += 1

    _cache_events.append({
        "hit": hit,
        "phase": phase,
        "model": model,
        "tokens_saved": tokens_saved,
        "timestamp": datetime.now().isoformat(),
    })


@router.get("/stats")
async def get_cache_stats() -> dict[str, Any]:
    """Return LiteLLM semantic cache statistics."""
    total_requests = _cache_hits + _cache_misses
    hit_rate = _cache_hits / total_requests if total_requests > 0 else 0.0

    # Try to get Qdrant collection info
    total_vectors = 0
    collection_status = "unknown"
    try:
        from qdrant_client import QdrantClient
        client = QdrantClient(url=config.qdrant_url, timeout=5)
        info = client.get_collection(config.cache.collection_name)
        total_vectors = info.points_count or 0
        collection_status = info.status.value if info.status else "unknown"
    except Exception as e:
        logger.debug("Could not get cache collection info: %s", e)

    # Recent hits (last 10)
    recent_hits = [e for e in reversed(_cache_events) if e["hit"]][:10]

    return {
        "enabled": config.cache.enabled,
        "threshold": config.cache.similarity_threshold,
        "ttl": config.cache.ttl,
        "collection_name": config.cache.collection_name,
        "collection_status": collection_status,
        "total_vectors": total_vectors,
        "requests": total_requests,
        "hits": _cache_hits,
        "misses": _cache_misses,
        "hit_rate": round(hit_rate, 3),
        "recent_hits": recent_hits,
    }
