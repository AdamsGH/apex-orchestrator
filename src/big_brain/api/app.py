"""FastAPI application for APEX Orchestrator."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from big_brain.api.routes import graph, runs, skills, stats, stream, tasks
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

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: build and store LangGraph. Shutdown: cleanup."""
    # Register LiteLLM callback for cost tracking
    register_litellm_callback()
    logger.info("LiteLLM cost tracking callback registered")

    app.state.graph = build_graph()
    app.state.runs = {}
    logger.info("LangGraph compiled and ready")
    yield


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
app.include_router(graph.router)
app.include_router(stream.router)


@app.get("/health")
async def health():
    """Health check endpoint."""
    return JSONResponse({"status": "ok"})


@app.get("/")
async def root():
    """Root endpoint."""
    return JSONResponse({"message": "APEX Orchestrator API", "version": "0.1.0"})
