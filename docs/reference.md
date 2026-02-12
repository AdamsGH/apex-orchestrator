# Command Reference

Complete reference for all APEX commands.

## Quick Reference

```bash
# Start services
docker compose up -d

# Run task
docker compose exec orchestrator python -m big_brain "Task description"

# View logs
docker compose logs -f orchestrator

# Stop services
docker compose down
```

## Daily Commands

### Service Management

```bash
# Start all services
docker compose up -d

# Start with logs
docker compose up

# Stop services
docker compose down

# Stop and remove volumes (reset data)
docker compose down -v

# Restart specific service
docker compose restart orchestrator

# Check status
docker compose ps

# View logs
docker compose logs
docker compose logs orchestrator
docker compose logs -f orchestrator  # follow mode
docker compose logs --tail=100 orchestrator

# Enter container
docker compose exec orchestrator bash
```

### Task Execution

#### CLI

```bash
# Basic task
docker compose exec orchestrator python -m big_brain "Add feature"

# Dry run (preview only, no execution)
docker compose exec orchestrator python -m big_brain "Refactor code" --dry-run

# Verbose logging
docker compose exec orchestrator python -m big_brain "Fix bug" --verbose

# Standalone mode
docker compose -f docker-compose.standalone.yaml exec orchestrator \
  python -m big_brain "Task"
```

#### REST API

```bash
# Health check
curl http://localhost:7352/health

# Create task
curl -X POST http://localhost:7352/tasks \
  -H "Content-Type: application/json" \
  -d '{"description":"Add user endpoint"}'

# Get task
curl http://localhost:7352/tasks/{task_id}

# List tasks
curl http://localhost:7352/tasks

# Create run
curl -X POST http://localhost:7352/runs \
  -H "Content-Type: application/json" \
  -d '{"task_id":"<task-id>"}'

# Get run status
curl http://localhost:7352/runs/{run_id}

# Stream progress (SSE)
curl -N http://localhost:7352/stream/{run_id}

# Get statistics
curl http://localhost:7352/stats

# List skills
curl http://localhost:7352/skills

# Get graph structure
curl http://localhost:7352/graph
```

#### Python API

```python
import httpx
import asyncio

async def run_task(description: str):
    async with httpx.AsyncClient() as client:
        # Create task
        task_resp = await client.post(
            "http://localhost:7352/tasks",
            json={"description": description}
        )
        task_id = task_resp.json()["id"]

        # Start run
        run_resp = await client.post(
            "http://localhost:7352/runs",
            json={"task_id": task_id}
        )
        run_id = run_resp.json()["id"]

        # Stream progress
        async with client.stream(
            "GET", f"http://localhost:7352/stream/{run_id}"
        ) as stream:
            async for line in stream.aiter_lines():
                if line.startswith("data: "):
                    print(line[6:])

# Usage
asyncio.run(run_task("Add health check"))
```

### Indexing

```bash
# Index codebase
docker compose exec orchestrator python -m big_brain.context.indexer

# Reindex (after major changes)
docker compose exec orchestrator python -m big_brain.context.indexer --reindex

# Check Qdrant collections
curl http://localhost:7350/collections

# Reset Qdrant
docker compose down qdrant
docker volume rm apex_qdrant_data
docker compose up -d qdrant
docker compose exec orchestrator python -m big_brain.context.indexer
```

## Updates & Maintenance

### Update APEX

#### Submodule

```bash
cd apex
git fetch origin
git pull origin main
docker compose build --no-cache
docker compose down && docker compose up -d

# Commit update
cd ..
git add apex
git commit -m "chore: update APEX orchestrator"
git push
```

#### Standalone

```bash
git pull origin main
docker compose -f docker-compose.standalone.yaml build --no-cache
docker compose -f docker-compose.standalone.yaml down
docker compose -f docker-compose.standalone.yaml up -d
```

### Docker Cleanup

```bash
# Remove containers
docker compose down

# Remove containers and volumes
docker compose down -v

# Remove images
docker compose down --rmi all

# Full Docker cleanup (CAUTION!)
docker system prune -a
```

## Configuration

### Environment Variables

```bash
# Create .env from example
cp .env.example .env

# Edit
nano .env

# Verify loaded
docker compose exec orchestrator env | grep OPENROUTER

# Test with specific model
ORCHESTRATOR_MODEL=anthropic/claude-opus-4 docker compose up -d
```

### Port Configuration

Edit `docker-compose.yaml`:

```yaml
services:
  orchestrator:
    ports:
      - "7362:8585"  # Change 7352 to 7362
```

## Git Submodule Commands

```bash
# Clone project with submodules
git clone --recurse-submodules <repo-url>

# Initialize submodules in existing clone
git submodule update --init --recursive

# Update all submodules
git submodule update --remote --merge

# Update specific submodule
cd apex
git checkout main
git pull
cd ..
git add apex
git commit -m "Update APEX"

# Remove submodule
git submodule deinit apex
git rm apex
rm -rf .git/modules/apex
```

## Debugging

### Check Service Health

```bash
# All services
docker compose ps

# Healthcheck logs
docker compose logs | grep -i health

# Individual services
curl http://localhost:7350/healthz  # Qdrant
curl http://localhost:7351/health   # MCP
curl http://localhost:7352/health   # Orchestrator
curl http://localhost:7353          # UI
```

### Verify Workspace

```bash
# Check mount
docker compose exec orchestrator ls /workspace

# Check permissions
docker compose exec orchestrator ls -la /workspace

# Verify git
docker compose exec orchestrator git -C /workspace status

# Check Python packages
docker compose exec orchestrator pip list

# Check Node packages (MCP)
docker compose exec mcp-server npm list
```

### Inspect Configuration

```bash
# Validate docker-compose.yaml
docker compose config

# Check environment
docker compose exec orchestrator env

# View networks
docker network ls | grep orchestrator
docker network inspect apex_orchestrator

# View volumes
docker volume ls | grep apex
```

### Common Issues

#### Services won't start

```bash
docker compose logs
docker compose build --no-cache
docker compose up -d
```

#### API returns 500

```bash
docker compose logs orchestrator | tail -50
docker compose exec orchestrator env | grep OPENROUTER
```

#### Workspace not found

```bash
docker compose exec orchestrator ls /workspace
docker compose config | grep -A 5 volumes
```

#### Permission denied

```bash
chmod -R +r /path/to/project
docker compose run --user $(id -u):$(id -g) orchestrator ...
```

## Useful Aliases

Add to `~/.bashrc` or `~/.zshrc`:

```bash
# APEX shortcuts
alias apex-up='cd apex && docker compose up -d'
alias apex-down='cd apex && docker compose down'
alias apex-logs='cd apex && docker compose logs -f orchestrator'
alias apex-run='cd apex && docker compose exec orchestrator python -m big_brain'
alias apex-status='cd apex && docker compose ps'
alias apex-index='cd apex && docker compose exec orchestrator python -m big_brain.context.indexer'

# Usage
apex-up
apex-run "Add feature"
apex-logs
apex-status
apex-down
```

## Task Examples

```bash
# Backend
docker compose exec orchestrator python -m big_brain \
  "Add CRUD endpoints for Product model"

# Frontend
docker compose exec orchestrator python -m big_brain \
  "Create React component for user profile"

# Database
docker compose exec orchestrator python -m big_brain \
  "Add migration for user_roles table"

# Refactoring
docker compose exec orchestrator python -m big_brain \
  "Refactor authentication to use JWT"

# Bug fix
docker compose exec orchestrator python -m big_brain \
  "Fix N+1 query in users endpoint"

# Tests
docker compose exec orchestrator python -m big_brain \
  "Add unit tests for User service"
```

## Service URLs

| Service | URL | Description |
|---------|-----|-------------|
| Orchestrator API | http://localhost:7352 | REST + SSE |
| API Docs | http://localhost:7352/docs | Swagger UI |
| API ReDoc | http://localhost:7352/redoc | ReDoc |
| UI Dashboard | http://localhost:7353 | React UI |
| MCP Server | http://localhost:7351/health | Tool server |
| Qdrant | http://localhost:7350 | Vector DB |
| Qdrant Dashboard | http://localhost:7350/dashboard | Web UI |

## Development Workflow

```bash
# Create feature branch
cd apex
git checkout -b feature/new-worker

# Make changes
# ...

# Test locally
docker compose down
docker compose build
docker compose up -d

# Commit and push
git add .
git commit -m "feat: add new worker"
git push origin feature/new-worker

# Create PR
gh pr create --title "Add new worker" --body "Description"
```

## Backup & Restore

```bash
# Backup Qdrant data
docker compose exec qdrant tar czf /tmp/qdrant-backup.tar.gz /qdrant/storage
docker compose cp qdrant:/tmp/qdrant-backup.tar.gz ./qdrant-backup.tar.gz

# Restore
docker compose cp ./qdrant-backup.tar.gz qdrant:/tmp/
docker compose exec qdrant tar xzf /tmp/qdrant-backup.tar.gz -C /
docker compose restart qdrant
```

## Next Steps

- [Getting Started](getting-started.md) - Quick start guide
- [Integration Guide](integration.md) - Integrate into your project
- [README](../README.md) - Full documentation
