"""RAG (Retrieval-Augmented Generation) client for Qdrant."""

from __future__ import annotations

import logging
from typing import Any, Callable

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    PointStruct,
    VectorParams,
)

logger = logging.getLogger(__name__)

# Default embedding dimension for all-MiniLM-L6-v2
DEFAULT_VECTOR_SIZE = 384

# Collection names
COLLECTION_CODE = "code"
COLLECTION_DOCS = "docs"

ALL_COLLECTIONS = {
    COLLECTION_CODE: "Source code chunks",
    COLLECTION_DOCS: "Documentation chunks",
}


class QdrantRAG:
    """Async client for Qdrant vector database operations.

    Handles vector search, upsertion, and collection management.
    """

    def __init__(
        self,
        url: str,
        api_key: str | None = None,
        vector_size: int = DEFAULT_VECTOR_SIZE,
    ) -> None:
        """Initialize Qdrant RAG client.

        Args:
            url: Qdrant server URL.
            api_key: Optional API key for authentication.
            vector_size: Embedding vector dimension.
        """
        self.url = url
        self.api_key = api_key
        self.vector_size = vector_size
        self._client: AsyncQdrantClient | None = None

    @property
    def client(self) -> AsyncQdrantClient:
        """Get the Qdrant client instance (creates if needed).
        
        Note: This is a synchronous property that returns the client instance.
        The client itself is async, so you still need to await its methods.
        """
        if self._client is None:
            self._client = AsyncQdrantClient(
                url=self.url,
                api_key=self.api_key,
            )
        return self._client

    async def _get_client(self) -> AsyncQdrantClient:
        """Lazily create and return the async Qdrant client."""
        if self._client is None:
            self._client = AsyncQdrantClient(
                url=self.url,
                api_key=self.api_key,
            )
        return self._client

    async def close(self) -> None:
        """Close the Qdrant client connection."""
        if self._client is not None:
            await self._client.close()
            self._client = None

    async def ensure_collections(self) -> None:
        """Ensure required collections exist with proper config.

        Creates collections for code and docs if they don't exist.
        Uses cosine distance which works well with sentence-transformers.
        """
        client = await self._get_client()

        existing = {c.name for c in (await client.get_collections()).collections}

        for name, description in ALL_COLLECTIONS.items():
            if name not in existing:
                await client.create_collection(
                    collection_name=name,
                    vectors_config=VectorParams(
                        size=self.vector_size,
                        distance=Distance.COSINE,
                    ),
                )
                logger.info("Created collection '%s' (%s)", name, description)
            else:
                logger.debug("Collection '%s' already exists", name)

    async def upsert(self, collection: str, points: list[dict[str, Any]]) -> None:
        """Insert or update points in a collection.

        Args:
            collection: Name of the collection.
            points: List of dicts with 'id', 'vector', and 'payload' keys.
                    Points with vector=None are skipped.
        """
        client = await self._get_client()

        # Filter out points without vectors
        valid_points = [
            PointStruct(
                id=p["id"],
                vector=p["vector"],
                payload=p.get("payload", {}),
            )
            for p in points
            if p.get("vector") is not None
        ]

        if not valid_points:
            logger.warning("No valid points to upsert (all vectors are None)")
            return

        # Batch upsert in chunks of 100
        batch_size = 100
        for i in range(0, len(valid_points), batch_size):
            batch = valid_points[i : i + batch_size]
            await client.upsert(
                collection_name=collection,
                points=batch,
            )

        logger.info(
            "Upserted %d points into '%s' (%d skipped — no vector)",
            len(valid_points),
            collection,
            len(points) - len(valid_points),
        )

    async def search(
        self,
        query_vector: list[float],
        collection: str,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Search for similar vectors in a collection.

        Args:
            query_vector: Embedding vector for the query.
            collection: Name of the collection to search.
            limit: Maximum number of results to return.

        Returns:
            List of search results with score and payload.
        """
        client = await self._get_client()

        results = await client.query_points(
            collection_name=collection,
            query=query_vector,
            limit=limit,
        )

        return [
            {
                "id": str(point.id),
                "score": point.score,
                **point.payload,
            }
            for point in results.points
        ]

    async def search_text(
        self,
        query: str,
        collection: str,
        embed_fn: Callable[[str], list[float]],
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Search using text query — embeds the query first, then searches.

        Args:
            query: Search query text.
            collection: Collection to search.
            embed_fn: Callable that takes a string and returns a list[float].
            limit: Max results.

        Returns:
            List of search results with score and payload.
        """
        query_vector = embed_fn(query)
        return await self.search(query_vector, collection, limit)

    async def get_collection_stats(self, collection: str) -> dict[str, Any]:
        """Get detailed statistics for a collection by scanning all points.

        Args:
            collection: Name of the collection.

        Returns:
            Dict with distribution, total_chars, avg_chunk_size, language counts.
        """
        client = await self._get_client()

        language_counts: dict[str, int] = {}
        total_chars = 0
        chunk_sizes: list[int] = []
        next_offset: int | None = None

        try:
            # Use scroll API to efficiently get all points
            while True:
                points, next_offset = await client.scroll(
                    collection_name=collection,
                    limit=1000,
                    offset=next_offset,
                )

                if not points:
                    break

                for point in points:
                    if point.payload:
                        language = point.payload.get("language", "unknown")
                        language_counts[language] = language_counts.get(language, 0) + 1

                        # Calculate character count and chunk size
                        text = point.payload.get("text", "")
                        if text:
                            char_count = len(text)
                            total_chars += char_count
                            chunk_sizes.append(char_count)

                # Check if there are more pages
                if next_offset is None:
                    break

        except Exception as e:
            logger.warning(f"Error scanning collection {collection}: {e}")

        avg_chunk_size = (
            sum(chunk_sizes) // len(chunk_sizes)
            if chunk_sizes
            else 0
        )

        return {
            "language_counts": language_counts,
            "total_chars": total_chars,
            "avg_chunk_size": avg_chunk_size,
            "total_points": sum(language_counts.values()),
        }
