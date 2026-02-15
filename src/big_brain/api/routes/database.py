"""APEX API: database management and statistics."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/database", tags=["database"])


class DatabaseStats(BaseModel):
    """Database statistics."""

    db_path: str = Field(description="Path to SQLite database file")
    db_size_bytes: int = Field(description="Database file size in bytes")
    db_size_mb: float = Field(description="Database file size in MB")
    checkpoint_count: int = Field(description="Total number of checkpoints")
    thread_count: int = Field(description="Total number of unique threads")
    write_count: int = Field(description="Total number of writes")


class CleanupRequest(BaseModel):
    """Request for database cleanup."""

    strategy: Literal["keep_final_only", "keep_last_n", "delete_all"] = Field(
        default="keep_final_only",
        description="Cleanup strategy: keep_final_only (keep only last checkpoint per thread), keep_last_n (keep last N checkpoints per thread), delete_all (delete everything)"
    )
    keep_count: int = Field(
        default=3,
        ge=1,
        description="Number of checkpoints to keep per thread (only for keep_last_n strategy)"
    )


class CleanupResponse(BaseModel):
    """Response from database cleanup."""

    checkpoints_deleted: int = Field(description="Number of checkpoints deleted")
    writes_deleted: int = Field(description="Number of writes deleted")
    size_before_bytes: int = Field(description="Database size before cleanup (bytes)")
    size_after_bytes: int = Field(description="Database size after cleanup (bytes)")
    size_freed_mb: float = Field(description="Space freed in MB")


class CheckpointInfo(BaseModel):
    """Information about a single checkpoint."""

    checkpoint_id: str = Field(description="Checkpoint ID")
    parent_checkpoint_id: str | None = Field(description="Parent checkpoint ID")
    checkpoint_type: str = Field(description="Checkpoint type")
    metadata: dict[str, Any] = Field(description="Checkpoint metadata")


class ThreadInfo(BaseModel):
    """Information about a thread with its checkpoints."""

    thread_id: str = Field(description="Thread ID")
    checkpoint_count: int = Field(description="Number of checkpoints")
    latest_checkpoint_id: str = Field(description="Latest checkpoint ID")
    status: str | None = Field(description="Task status from latest checkpoint")
    task_description: str | None = Field(description="Task description from latest checkpoint")


class DatabaseDetails(BaseModel):
    """Detailed database contents."""

    threads: list[ThreadInfo] = Field(description="List of threads with checkpoint info")


@router.get("/stats", response_model=DatabaseStats)
async def get_database_stats(request: Request):
    """Get current database statistics.

    Returns information about:
    - Database file size
    - Number of checkpoints stored
    - Number of unique threads
    - Number of writes

    This helps monitor database growth and decide when to run cleanup.
    """
    # Get database path from config
    from big_brain.config import config
    db_path = Path(config.checkpointer_db_path)

    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Database file not found")

    # Get file size
    size_bytes = db_path.stat().st_size
    size_mb = size_bytes / (1024 * 1024)

    # Query checkpoint count
    checkpointer = request.app.state.graph.checkpointer

    # Use raw SQL to get counts efficiently
    import aiosqlite
    async with aiosqlite.connect(str(db_path)) as db:
        # Count checkpoints
        cursor = await db.execute("SELECT COUNT(*) FROM checkpoints")
        row = await cursor.fetchone()
        checkpoint_count = row[0] if row else 0

        # Count unique threads
        cursor = await db.execute("SELECT COUNT(DISTINCT thread_id) FROM checkpoints")
        row = await cursor.fetchone()
        thread_count = row[0] if row else 0

        # Count writes
        cursor = await db.execute("SELECT COUNT(*) FROM writes")
        row = await cursor.fetchone()
        write_count = row[0] if row else 0

    return DatabaseStats(
        db_path=str(db_path),
        db_size_bytes=size_bytes,
        db_size_mb=round(size_mb, 2),
        checkpoint_count=checkpoint_count,
        thread_count=thread_count,
        write_count=write_count,
    )


@router.get("/details", response_model=DatabaseDetails)
async def get_database_details(request: Request):
    """Get detailed information about database contents.

    Returns a list of all threads (tasks) with their checkpoint counts and latest status.
    Useful for understanding what's stored in the database and identifying potential cleanup targets.
    """
    from big_brain.config import config
    db_path = Path(config.checkpointer_db_path)

    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Database file not found")

    threads_info: list[ThreadInfo] = []

    import aiosqlite
    async with aiosqlite.connect(str(db_path)) as db:
        # Get all unique threads
        cursor = await db.execute("""
            SELECT DISTINCT thread_id
            FROM checkpoints
            ORDER BY thread_id
        """)
        threads = await cursor.fetchall()

        for (thread_id,) in threads:
            # Count checkpoints for this thread
            cursor = await db.execute("""
                SELECT COUNT(*)
                FROM checkpoints
                WHERE thread_id = ?
            """, (thread_id,))
            row = await cursor.fetchone()
            checkpoint_count = row[0] if row else 0

            # Get latest checkpoint
            cursor = await db.execute("""
                SELECT checkpoint_id, metadata, checkpoint
                FROM checkpoints
                WHERE thread_id = ?
                ORDER BY rowid DESC
                LIMIT 1
            """, (thread_id,))
            row = await cursor.fetchone()

            if row:
                latest_checkpoint_id, metadata_json, checkpoint_blob = row

                # Try to extract status and description from checkpoint
                import json
                import pickle

                status = None
                task_description = None

                try:
                    # Checkpoint is pickled, try to unpickle
                    checkpoint_data = pickle.loads(checkpoint_blob)
                    if isinstance(checkpoint_data, dict):
                        # LangGraph checkpoint structure: checkpoint_data['channel_values']
                        channel_values = checkpoint_data.get('channel_values', {})
                        status = channel_values.get('status')
                        task_description = channel_values.get('task_description')
                except Exception:
                    # If unpickling fails, leave as None
                    pass

                threads_info.append(ThreadInfo(
                    thread_id=thread_id,
                    checkpoint_count=checkpoint_count,
                    latest_checkpoint_id=latest_checkpoint_id,
                    status=str(status) if status else None,
                    task_description=task_description,
                ))

    return DatabaseDetails(threads=threads_info)


@router.post("/cleanup", response_model=CleanupResponse)
async def cleanup_database(request: Request, cleanup_req: CleanupRequest = CleanupRequest()):
    """Clean up old checkpoints to reduce database size.

    Strategies:
    - keep_final_only: Keep only the last checkpoint for each thread (default)
    - keep_last_n: Keep last N checkpoints per thread (configurable)
    - delete_all: Delete ALL checkpoints (dangerous! only for testing)

    Returns statistics about what was deleted and how much space was freed.
    """
    from big_brain.config import config
    db_path = Path(config.checkpointer_db_path)

    if not db_path.exists():
        raise HTTPException(status_code=404, detail="Database file not found")

    # Get size before
    size_before = db_path.stat().st_size
    logger.info(f"Database cleanup started. Size before: {size_before / (1024 * 1024):.2f} MB, strategy: {cleanup_req.strategy}")

    # Perform cleanup
    import aiosqlite
    async with aiosqlite.connect(str(db_path)) as db:
        # Enable WAL mode and set page_size for better VACUUM performance
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA page_size=4096")

        if cleanup_req.strategy == "delete_all":
            # Delete everything (for testing only)
            cursor = await db.execute("SELECT COUNT(*) FROM checkpoints")
            row = await cursor.fetchone()
            checkpoints_deleted = row[0] if row else 0

            cursor = await db.execute("SELECT COUNT(*) FROM writes")
            row = await cursor.fetchone()
            writes_deleted = row[0] if row else 0

            await db.execute("DELETE FROM writes")
            await db.execute("DELETE FROM checkpoints")
            await db.commit()

        elif cleanup_req.strategy == "keep_final_only":
            # Keep only the last checkpoint for each thread
            # First, get count before deletion
            cursor = await db.execute("SELECT COUNT(*) FROM checkpoints")
            row = await cursor.fetchone()
            total_before = row[0] if row else 0

            # Delete old checkpoints (keep only latest per thread)
            await db.execute("""
                DELETE FROM checkpoints
                WHERE rowid NOT IN (
                    SELECT MAX(rowid)
                    FROM checkpoints
                    GROUP BY thread_id, checkpoint_ns
                )
            """)

            # Delete orphaned writes (writes without corresponding checkpoint)
            await db.execute("""
                DELETE FROM writes
                WHERE NOT EXISTS (
                    SELECT 1 FROM checkpoints c
                    WHERE c.thread_id = writes.thread_id
                      AND c.checkpoint_ns = writes.checkpoint_ns
                      AND c.checkpoint_id = writes.checkpoint_id
                )
            """)

            await db.commit()

            # Count after
            cursor = await db.execute("SELECT COUNT(*) FROM checkpoints")
            row = await cursor.fetchone()
            total_after = row[0] if row else 0

            checkpoints_deleted = total_before - total_after

            cursor = await db.execute("SELECT COUNT(*) FROM writes")
            row = await cursor.fetchone()
            writes_deleted = 0  # We don't track writes before, so estimate

        elif cleanup_req.strategy == "keep_last_n":
            # Keep last N checkpoints per thread
            n = cleanup_req.keep_count

            cursor = await db.execute("SELECT COUNT(*) FROM checkpoints")
            row = await cursor.fetchone()
            total_before = row[0] if row else 0

            # Get unique threads
            cursor = await db.execute("SELECT DISTINCT thread_id, checkpoint_ns FROM checkpoints")
            threads = await cursor.fetchall()

            # For each thread, delete all but last N checkpoints
            for thread_id, checkpoint_ns in threads:
                # Get checkpoint IDs ordered by creation time
                cursor = await db.execute(f"""
                    SELECT checkpoint_id
                    FROM checkpoints
                    WHERE thread_id = ? AND checkpoint_ns = ?
                    ORDER BY rowid DESC
                    LIMIT -1 OFFSET ?
                """, (thread_id, checkpoint_ns, n))

                old_checkpoints = await cursor.fetchall()

                # Delete old checkpoints
                for (old_checkpoint_id,) in old_checkpoints:
                    await db.execute("""
                        DELETE FROM checkpoints
                        WHERE thread_id = ? AND checkpoint_ns = ? AND checkpoint_id = ?
                    """, (thread_id, checkpoint_ns, old_checkpoint_id))

                    # Delete associated writes
                    await db.execute("""
                        DELETE FROM writes
                        WHERE thread_id = ? AND checkpoint_ns = ? AND checkpoint_id = ?
                    """, (thread_id, checkpoint_ns, old_checkpoint_id))

            await db.commit()

            cursor = await db.execute("SELECT COUNT(*) FROM checkpoints")
            row = await cursor.fetchone()
            total_after = row[0] if row else 0

            checkpoints_deleted = total_before - total_after
            writes_deleted = 0

        else:
            raise HTTPException(status_code=400, detail=f"Unknown cleanup strategy: {cleanup_req.strategy}")

        # Ensure all changes are committed before VACUUM
        await db.commit()
        logger.info(f"Deleted {checkpoints_deleted} checkpoints, {writes_deleted} writes")

        # Optimize and reclaim space
        # First run ANALYZE to update query planner statistics
        await db.execute("ANALYZE")
        logger.info("Database ANALYZE completed")

        # Then VACUUM to rebuild database and reclaim space
        # VACUUM requires that there are no active transactions
        await db.execute("VACUUM")
        logger.info("Database VACUUM completed")

        # Checkpoint WAL to merge WAL file back into main database
        await db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        logger.info("WAL checkpoint completed")

    # Get size after
    size_after = db_path.stat().st_size
    size_freed_mb = (size_before - size_after) / (1024 * 1024)
    logger.info(f"Cleanup completed. Size after: {size_after / (1024 * 1024):.2f} MB, freed: {size_freed_mb:.2f} MB")

    return CleanupResponse(
        checkpoints_deleted=checkpoints_deleted,
        writes_deleted=writes_deleted,
        size_before_bytes=size_before,
        size_after_bytes=size_after,
        size_freed_mb=round(size_freed_mb, 2),
    )
