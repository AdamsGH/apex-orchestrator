# APEX Big Brain — Conventions

## Stack
- Python 3.12, type hints everywhere
- LangGraph 0.4+ (StateGraph, Send API for parallel workers)
- FastAPI 0.115+
- Pydantic V2
- aiohttp for async HTTP
- Qdrant client (qdrant-client)
- structlog for logging

## Style
- All code in English
- Docstrings for public functions
- `from __future__ import annotations` in every file
- Async by default
- Nodes are pure functions: (state) -> partial state update

## Architecture
- `graph/state.py` is the single source of truth (shared types)
- Workers spawn Aider as subprocess, NOT direct LLM calls
- MCP communication via quick_hands over stdio
- Context engine uses RAG (Qdrant) + MCP tools

## Existing code
- `context/engine.py` — ContextEngine already exists, use it
- `context/rag.py` — RAG client already exists
- `context/mcp_client.py` — MCP client already exists
- `api/app.py` — FastAPI app already exists, add routers to it
