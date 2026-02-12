# Getting Started with APEX

Get APEX up and running in 5 minutes.

## Prerequisites

- Docker and Docker Compose installed
- OpenRouter API key ([get one here](https://openrouter.ai/keys))
- Git (for submodule method)

## Quick Start

### As Git Submodule (Recommended for project integration)

```bash
# 1. Add APEX to your project
cd /path/to/your-project
git submodule add https://github.com/USERNAME/apex-orchestrator.git apex

# 2. Configure
cd apex
cp .env.example .env
echo "OPENROUTER_API_KEY=your-key-here" >> .env

# 3. Start services
docker compose up -d

# 4. Wait for health checks (~30s)
docker compose ps

# 5. Index your codebase (optional but recommended)
docker compose exec orchestrator python -m big_brain.context.indexer

# 6. Run your first task
docker compose exec orchestrator python -m big_brain "Add health check endpoint"

# 7. Open UI (optional)
open http://localhost:7353
```

### Standalone (For testing or multi-project use)

```bash
# 1. Clone APEX
git clone https://github.com/USERNAME/apex-orchestrator.git
cd apex-orchestrator

# 2. Configure
cp .env.example .env
echo "OPENROUTER_API_KEY=your-key-here" >> .env

# 3. Point to your project
export WORKSPACE_PATH=/path/to/your/project

# 4. Start (using standalone config)
docker compose -f docker-compose.standalone.yaml up -d

# 5. Wait for health checks
docker compose -f docker-compose.standalone.yaml ps

# 6. Index target project
docker compose -f docker-compose.standalone.yaml exec orchestrator \
  python -m big_brain.context.indexer

# 7. Run a task
docker compose -f docker-compose.standalone.yaml exec orchestrator \
  python -m big_brain "Analyze project structure"
```

## Verify Installation

### Check API

```bash
curl http://localhost:7352/health
# Expected: {"status":"healthy"}
```

### Check UI

Open http://localhost:7353 in browser.

### Check Services

```bash
docker compose ps
# All services should show "healthy"
```

## Your First Task

### CLI

```bash
docker compose exec orchestrator python -m big_brain \
  "Add logging to the User model"
```

### API

```bash
# Create task
TASK_ID=$(curl -s -X POST http://localhost:7352/tasks \
  -H "Content-Type: application/json" \
  -d '{"description":"Add user registration endpoint"}' \
  | jq -r '.id')

# Start run
RUN_ID=$(curl -s -X POST http://localhost:7352/runs \
  -H "Content-Type: application/json" \
  -d "{\"task_id\":\"$TASK_ID\"}" \
  | jq -r '.id')

# Stream progress
curl -N http://localhost:7352/stream/$RUN_ID
```

### UI

1. Open http://localhost:7353
2. Click "New Task"
3. Enter: "Add health check endpoint"
4. Click "Run"
5. Watch real-time progress

## Configuration

### Minimal .env

```bash
OPENROUTER_API_KEY=sk-or-v1-your-key-here
```

### Recommended .env

```bash
# Required
OPENROUTER_API_KEY=sk-or-v1-your-key-here

# Models (optional, defaults shown)
ORCHESTRATOR_MODEL=anthropic/claude-sonnet-4-20250514
WORKER_MODEL=anthropic/claude-haiku-4-5-20241022
WORKER_CHEAP_MODEL=deepseek/deepseek-chat

# Execution
WORKER_PARALLEL_LIMIT=4
OPENHANDS_MAX_STEPS=30

# Routing (0=cheap, 1=strong)
ROUTELLM_THRESHOLD=0.5
```

## Common Commands

### Start/Stop

```bash
# Start
docker compose up -d

# Stop
docker compose down

# Restart
docker compose restart orchestrator

# View logs
docker compose logs -f orchestrator
```

### Run Tasks

```bash
# Simple
docker compose exec orchestrator python -m big_brain "Add feature"

# Dry run (see plan without execution)
docker compose exec orchestrator python -m big_brain "Refactor auth" --dry-run

# Verbose
docker compose exec orchestrator python -m big_brain "Fix bug" --verbose
```

### Update APEX

```bash
# Submodule
cd apex && git pull origin main

# Standalone
git pull origin main

# Rebuild if needed
docker compose build --no-cache
docker compose up -d
```

## Service URLs

| Service | URL | Description |
|---------|-----|-------------|
| API | http://localhost:7352 | REST + SSE endpoints |
| API Docs | http://localhost:7352/docs | Swagger UI |
| UI Dashboard | http://localhost:7353 | React dashboard |
| MCP Server | http://localhost:7351/health | Tool server |
| Qdrant | http://localhost:7350/dashboard | Vector DB |

## Troubleshooting

### Services won't start

```bash
# Check logs
docker compose logs

# Rebuild
docker compose build --no-cache
docker compose up -d
```

### API returns errors

```bash
# Verify API key
docker compose exec orchestrator env | grep OPENROUTER

# Check orchestrator logs
docker compose logs orchestrator | tail -50
```

### Task fails

```bash
# Check workspace mount
docker compose exec orchestrator ls /workspace

# Verify git in workspace
docker compose exec orchestrator git -C /workspace status
```

### Port conflicts

Edit `docker-compose.yaml`:

```yaml
ports:
  - "7362:8585"  # Change 7352 to 7362
```

## Next Steps

- 📖 [Integration Guide](integration.md) - Integrate into your project
- 🔧 [Command Reference](reference.md) - All commands
- 🚀 [Migration Guide](migration.md) - Extract to separate repo

## Tips

- Use `--dry-run` to preview changes
- Index codebase after major changes
- Start with simple tasks
- Review generated code before committing

Happy orchestrating! 🎭
