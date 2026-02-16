"""FastAPI application for APEX Orchestrator."""
from __future__ import annotations

import logging
import os
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from big_brain.api.routes import cache, database, docker, env, git, graph, logs, mcp, rag, runs, skills, stats, stream, tasks
from big_brain.config import config
from big_brain.graph.builder import build_graph
from big_brain.workers.git_isolation import cleanup_all_worktrees

# Configure logging
log_level = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, log_level, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

# Reduce verbosity of third-party libraries
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("openai").setLevel(logging.WARNING)
logging.getLogger("langchain").setLevel(logging.WARNING)
logging.getLogger("asyncio").setLevel(logging.WARNING)
logging.getLogger("aiosqlite").setLevel(logging.WARNING)  # SQLite queries spam logs
logging.getLogger("langgraph").setLevel(logging.INFO)     # LangGraph internals

logger = logging.getLogger(__name__)

# Global checkpointer instance to prevent premature closure
checkpointer_instance = None


def _check_git_branch() -> None:
    """Log current git branch for debugging.
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=config.workspace_root,
            capture_output=True,
            text=True,
            timeout=5,
        )

        if result.returncode == 0:
            current_branch = result.stdout.strip()
            logger.info(f"Current git branch: {current_branch}")
    except subprocess.TimeoutExpired:
        logger.warning("Git branch check timed out (ignoring)")
    except FileNotFoundError:
        logger.warning("Git command not found (ignoring branch check)")
    except RuntimeError:
        raise  # Re-raise protected branch error
    except Exception as e:
        logger.warning(f"Git branch check failed: {e} (ignoring)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: build and store LangGraph. Shutdown: cleanup."""
    global checkpointer_instance

    # Check git branch (protect master/main)
    _check_git_branch()

    # Initialize AsyncSqliteSaver for persistent checkpointing
    db_path = config.checkpointer_db_path
    logger.info(f"Initializing AsyncSqliteSaver at {db_path}")

    # Create checkpointer using async context manager
    async with AsyncSqliteSaver.from_conn_string(db_path) as checkpointer:
        checkpointer_instance = checkpointer
        
        # Build graph with checkpointer
        app.state.graph = build_graph(checkpointer=checkpointer_instance)
        app.state.runs = {}
        app.state.tasks = {}  # Initialize tasks dict for tracking running tasks
        logger.info("LangGraph compiled and ready with persistent checkpointing")

        # Initialize LiteLLM semantic cache (Qdrant backend)
        if config.cache.enabled:
            try:
                import litellm
                from litellm.caching import Cache
                litellm.cache = Cache(
                    type="qdrant-semantic",
                    qdrant_api_base=config.qdrant_url.replace(":6333", ":6334"),
                    collection_name=config.cache.collection_name,
                    similarity_threshold=config.cache.similarity_threshold,
                )
                litellm.enable_cache()
                logger.info(
                    "LiteLLM Qdrant semantic cache enabled (collection=%s, threshold=%.2f)",
                    config.cache.collection_name,
                    config.cache.similarity_threshold,
                )
            except Exception as e:
                logger.warning("Failed to initialize LiteLLM cache: %s", e)

        # Initialize Langfuse observability (optional — only if keys are set)
        if os.getenv("LANGFUSE_PUBLIC_KEY"):
            try:
                import litellm
                litellm.callbacks = ["langfuse_otel"]
                logger.info("Langfuse OTEL observability enabled")
            except Exception as e:
                logger.warning("Failed to initialize Langfuse OTEL: %s", e)
        else:
            logger.info("Langfuse not configured (set LANGFUSE_PUBLIC_KEY to enable)")

        # Cleanup stale worktrees from previous runs
        try:
            await cleanup_all_worktrees(config.workspace_root)
        except Exception as e:
            logger.warning(f"Failed to cleanup stale worktrees on startup: {e}")

        # Restore run_id list from checkpointer history
        try:
            # Get all threads from checkpointer (config=None means all threads)
            all_states = checkpointer_instance.alist(config=None)
            restored_count = 0
            seen_threads = set()
            async for checkpoint_tuple in all_states:
                thread_id = checkpoint_tuple.config["configurable"]["thread_id"]
                if thread_id not in seen_threads:
                    app.state.runs[thread_id] = True
                    seen_threads.add(thread_id)
                    restored_count += 1
            logger.info(f"Restored {restored_count} tasks from checkpointer history")
        except Exception as e:
            logger.warning(f"Failed to restore tasks from checkpointer: {e}")

        yield
        
        # Cleanup: checkpointer will be closed automatically when exiting async with block
        logger.info("Checkpointer cleanup initiated")


app = FastAPI(
    title="APEX Orchestrator API",
    description="Autonomous Parallel EXecution system",
    version="0.2.0",  # Bumped to force OpenAPI schema refresh
    lifespan=lifespan,
)

# CORS for UI at :5174 / :7353
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(tasks.router)
app.include_router(runs.router)
app.include_router(skills.router)
app.include_router(stats.router)
app.include_router(database.router)
app.include_router(git.router)
app.include_router(docker.router)
app.include_router(env.router)
app.include_router(graph.router)
app.include_router(stream.router)
app.include_router(rag.router)
app.include_router(logs.router)
app.include_router(mcp.router)
app.include_router(cache.router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Log validation errors in detail."""
    logger.error(f"[DEBUG] Validation error for {request.method} {request.url.path}")
    logger.error(f"[DEBUG] Errors: {exc.errors()}")
    logger.error(f"[DEBUG] Body: {await request.body()}")
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
    )


@app.get("/health")
async def health():
    """Health check endpoint."""
    return JSONResponse({"status": "ok"})


@app.get("/")
async def root():
    """Root endpoint."""
    return JSONResponse({"message": "APEX Orchestrator API", "version": "0.2.0"})
