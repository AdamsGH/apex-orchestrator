"""FastAPI application for APEX Orchestrator."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from big_brain.api.routes import database, git, graph, runs, skills, stats, stream, tasks
from big_brain.config import config
from big_brain.graph.builder import build_graph
from big_brain.utils.cost_tracking import register_litellm_callback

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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: build and store LangGraph. Shutdown: cleanup."""
    global checkpointer_instance
    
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
        logger.info("LangGraph compiled and ready with persistent checkpointing")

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
app.include_router(graph.router)
app.include_router(stream.router)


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
