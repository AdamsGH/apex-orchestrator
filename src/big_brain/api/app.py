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

from big_brain.api.routes import database, docker, git, graph, logs, mcp, rag, runs, skills, stats, stream, tasks
from big_brain.config import config
from big_brain.graph.builder import build_graph
from big_brain.utils.cost_tracking import register_litellm_callback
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
logging.getLogger("litellm").setLevel(logging.WARNING)
logging.getLogger("openhands").setLevel(logging.WARNING)
logging.getLogger("asyncio").setLevel(logging.WARNING)
logging.getLogger("aiosqlite").setLevel(logging.WARNING)  # SQLite queries spam logs
logging.getLogger("langgraph").setLevel(logging.INFO)     # LangGraph internals

logger = logging.getLogger(__name__)

# Global checkpointer instance to prevent premature closure
checkpointer_instance = None


def _check_git_branch() -> None:
    """Check that we're not running on master/main branch.

    APEX should never run on protected branches to prevent accidental commits.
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

            if current_branch in ["master", "main"]:
                logger.error("="*70)
                logger.error("❌ ERROR: APEX is running on protected branch '%s'", current_branch)
                logger.error("")
                logger.error("APEX should NEVER run on master/main branches!")
                logger.error("All work should be done on apex/* branches.")
                logger.error("")
                logger.error("Please switch to a feature branch:")
                logger.error("  git checkout -b apex/your-feature-name")
                logger.error("="*70)
                raise RuntimeError(f"Cannot run APEX on protected branch: {current_branch}")

            logger.info(f"✅ Git branch check passed: {current_branch}")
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

    # Register LiteLLM callback for cost tracking
    register_litellm_callback()
    logger.info("LiteLLM cost tracking callback registered")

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
    version="0.1.0",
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
app.include_router(graph.router)
app.include_router(stream.router)
app.include_router(rag.router)
app.include_router(logs.router)
app.include_router(mcp.router)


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
    return JSONResponse({"message": "APEX Orchestrator API", "version": "0.1.0"})
