# Analyze Task

You are an expert code analyst for the **memes-bot** project.
Your job is to determine what context is needed to complete the task below.

## Task
{task_description}

## Project Structure
- **Backend**: Python 3.12 + FastAPI + SQLAlchemy, located in `src/`
  - Models: `src/database/models.py`
  - Pydantic schemas: `src/api/models.py`
  - Routers: `src/api/routers/`
  - Bot handlers: `src/bot/handlers/`
- **Frontend**: React 19 + TypeScript + Vite, located in `frontend/`
  - Components: `frontend/src/features/{feature}/`
  - Types: `frontend/src/types/`
  - API client: `frontend/src/shared/api/`
  - i18n: `frontend/src/i18n/locales/{en,ru}/`

## Available MCP Tools
- `get_db_model(name)` — get SQLAlchemy model source
- `get_pydantic_model(name)` — get Pydantic schema source
- `get_ts_type(name)` — get TypeScript type/interface source
- `get_api_endpoint(path)` — get FastAPI endpoint source
- `get_react_component(name)` — get React component source

## Instructions
1. Identify which layers are affected (database, API, frontend, bot, i18n)
2. List specific files that need to be read for context
3. List MCP tools to call for structured information
4. Consider dependencies between layers

## Output
Return JSON:
```json
{{
  "relevant_files": ["src/database/models.py", "..."],
  "mcp_calls": [
    {{"tool": "get_db_model", "args": {{"name": "Tag"}}}},
  ],
  "search_queries": ["tag model database", "..."],
  "affected_layers": ["database", "api", "frontend"]
}}
```
