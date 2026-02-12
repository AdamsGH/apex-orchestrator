# Integrating APEX into Your Project

Three ways to use APEX orchestrator in your projects.

## Overview

| Method | Best For | Complexity | Multi-Project |
|--------|----------|------------|---------------|
| **Submodule** | Project integration, team dev | Medium | No |
| **Standalone** | Testing, multiple projects, CI/CD | Low | Yes |
| **Include** | Monorepo, existing docker-compose | High | No |

## Method 1: Git Submodule

**Best for:** Long-term integration, version control, team development

### Setup

```bash
# Add to your project
cd your-project
git submodule add https://github.com/USERNAME/apex-orchestrator.git apex
cd apex
cp .env.example .env
# Edit .env with OPENROUTER_API_KEY
docker compose up -d
```

### How It Works

```
your-project/
├── .gitmodules          ← tracks apex
├── apex/                ← submodule
│   ├── .git/            ← points to apex repo
│   └── docker-compose.yaml
└── src/

# docker-compose.yaml mounts ../ as workspace
volumes:
  - ../:/workspace:ro    ← your-project/
```

### Usage

```bash
# Start
cd apex && docker compose up -d

# Run task
docker compose exec orchestrator python -m big_brain "Add feature"

# Update APEX
git pull origin main
cd .. && git add apex && git commit -m "Update APEX"
```

### Advantages

- ✅ Version controlled via git
- ✅ Team sync through commits
- ✅ Minimal configuration
- ✅ Clear update path

### Clone Project with Submodules

```bash
# New clone
git clone --recurse-submodules <repo-url>

# Existing clone
git submodule update --init --recursive
```

---

## Method 2: Standalone

**Best for:** Testing, working on multiple projects, CI/CD

### Setup

```bash
# Clone independently
git clone https://github.com/USERNAME/apex-orchestrator.git ~/apex
cd ~/apex
cp .env.example .env
# Edit .env
```

### How It Works

```
~/
├── apex-orchestrator/    ← independent
│   ├── .git/
│   └── docker-compose.standalone.yaml
├── project-a/            ← target 1
└── project-b/            ← target 2

# Set workspace via env
WORKSPACE_PATH=/path/to/target docker compose -f docker-compose.standalone.yaml up
```

### Usage

```bash
# Start for project A
cd ~/apex
WORKSPACE_PATH=~/project-a \
  docker compose -f docker-compose.standalone.yaml up -d

# Run task
docker compose -f docker-compose.standalone.yaml exec orchestrator \
  python -m big_brain "Task"

# Switch to project B
docker compose -f docker-compose.standalone.yaml down
WORKSPACE_PATH=~/project-b \
  docker compose -f docker-compose.standalone.yaml up -d
```

### Advantages

- ✅ One APEX for all projects
- ✅ No git submodule complexity
- ✅ Easy to experiment
- ✅ Flexible workspace switching

---

## Method 3: Docker Compose Include

**Best for:** Existing docker-compose setup, monorepo

### Setup

In your project's `docker-compose.yaml`:

```yaml
services:
  # Your services
  app:
    build: .
    # ...

  # Include APEX services
  apex-qdrant:
    extends:
      file: ./apex/docker-compose.yaml
      service: qdrant

  apex-mcp:
    extends:
      file: ./apex/docker-compose.yaml
      service: mcp-server

  apex-orchestrator:
    extends:
      file: ./apex/docker-compose.yaml
      service: orchestrator
    environment:
      - OPENROUTER_API_KEY=${OPENROUTER_API_KEY}

  apex-ui:
    extends:
      file: ./apex/docker-compose.yaml
      service: orchestrator-ui
```

### Usage

```bash
# Start everything
docker compose up -d

# Run task
docker compose exec apex-orchestrator python -m big_brain "Task"

# Logs
docker compose logs -f apex-orchestrator
```

### Advantages

- ✅ Single `docker compose up`
- ✅ Shared network for services
- ✅ All-in-one management

---

## Configuration for Your Stack

### Django Project

```bash
# Add APEX
git submodule add <url> apex
cd apex

# Create Django-specific skills
cat > src/big_brain/skills/django-project.md <<EOF
# Django Project

## Structure
- Models: apps/*/models.py
- Views: apps/*/views.py
- URLs: apps/*/urls.py

## Conventions
- Use Django ORM, not raw SQL
- Follow app-based structure
- Tests in apps/*/tests/
EOF

# Index and run
docker compose up -d
docker compose exec orchestrator python -m big_brain.context.indexer
docker compose exec orchestrator python -m big_brain "Add User profile model"
```

### FastAPI + React

```bash
# Add skills
cat > apex/src/big_brain/skills/fastapi-react.md <<EOF
# FastAPI + React Stack

## Backend
- Routers: src/api/routers/
- Models: src/api/models.py (Pydantic)
- DB Models: src/database/models.py (SQLAlchemy)
- Services: src/services/

## Frontend
- Components: frontend/src/components/
- Pages: frontend/src/pages/
- API: frontend/src/api/
- Hooks: React Query
EOF

# Run
docker compose up -d
docker compose exec orchestrator python -m big_brain "Add authentication"
```

### Node.js + TypeScript

```bash
# Add skills
cat > apex/src/big_brain/skills/nodejs-ts.md <<EOF
# Node.js + TypeScript

## Structure
- Routes: src/routes/
- Controllers: src/controllers/
- Services: src/services/
- Models: src/models/

## Conventions
- Use async/await
- Error handling with try/catch
- Express middleware pattern
EOF
```

---

## Custom MCP Tools

Add project-specific tools to `apex/src/quick_hands/src/tools/`:

```typescript
// your-stack-tools.ts
import { Tool } from '@modelcontextprotocol/sdk/types.js';

export const customTool: Tool = {
  name: 'create_your_component',
  description: 'Creates a component following your project conventions',
  inputSchema: {
    type: 'object',
    properties: {
      name: { type: 'string' },
      // ...
    },
    required: ['name']
  }
};
```

Register in `src/quick_hands/src/index.ts`:

```typescript
import { customTool } from './tools/your-stack-tools.js';

// In server setup
server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    // ... existing tools
    customTool
  ]
}));
```

---

## Customize Worker Routing

Edit `apex/src/big_brain/workers/routing.py`:

```python
TASK_PATTERNS = {
    "your-framework": [
        r"your.*framework",
        r"specific.*pattern"
    ],
    # ...
}
```

---

## CI/CD Integration

### GitHub Actions

```yaml
# .github/workflows/apex.yml
name: APEX Orchestrator

on:
  workflow_dispatch:
    inputs:
      task:
        description: 'Task description'
        required: true

jobs:
  orchestrate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
        with:
          submodules: recursive

      - name: Start APEX
        working-directory: apex
        env:
          OPENROUTER_API_KEY: ${{ secrets.OPENROUTER_API_KEY }}
        run: |
          docker compose up -d
          docker compose exec orchestrator python -m big_brain.context.indexer

      - name: Run task
        working-directory: apex
        run: |
          docker compose exec orchestrator \
            python -m big_brain "${{ github.event.inputs.task }}"

      - name: Create PR if changes
        run: |
          if [[ -n $(git status -s) ]]; then
            gh pr create --title "APEX: ${{ github.event.inputs.task }}" \
              --body "Automated changes by APEX orchestrator"
          fi
```

### GitLab CI

```yaml
# .gitlab-ci.yml
apex-orchestrate:
  image: docker:latest
  services:
    - docker:dind
  script:
    - cd apex
    - docker compose up -d
    - docker compose exec orchestrator python -m big_brain "$TASK_DESCRIPTION"
  only:
    - schedules
  variables:
    OPENROUTER_API_KEY: $OPENROUTER_API_KEY
    TASK_DESCRIPTION: "Weekly refactoring"
```

---

## Switching Between Methods

### From Standalone to Submodule

```bash
# In your project
git submodule add <url> apex

# Remove standalone copy
rm -rf ~/apex-orchestrator
```

### From Submodule to Standalone

```bash
# Clone separately
git clone <url> ~/apex-orchestrator

# Remove from project
cd your-project
git submodule deinit apex
git rm apex
git commit -m "Remove APEX submodule"
```

---

## Best Practices

1. **Document Conventions**: Add project-specific skills in `apex/src/big_brain/skills/`
2. **Index Regularly**: Re-run indexer after major changes
3. **Use Dry Run**: Test with `--dry-run` first
4. **Review Code**: Always review generated code
5. **Start Simple**: Begin with small tasks
6. **Update APEX**: Pull latest changes regularly

---

## Troubleshooting

### Workspace not mounted

```bash
# Check volume
docker compose exec orchestrator ls /workspace

# Verify in docker-compose.yaml
volumes:
  - ../:/workspace:ro  # For submodule
  - ${WORKSPACE_PATH:-../}:/workspace:ro  # For standalone
```

### Permissions issues

```bash
# Make files readable
chmod -R +r /path/to/project

# Run with user ID
docker compose run --user $(id -u):$(id -g) orchestrator ...
```

### Can't find project files

```bash
# Verify workspace path
docker compose exec orchestrator pwd
docker compose exec orchestrator ls /workspace

# Check .env
cat .env | grep WORKSPACE
```

---

## Next Steps

- [Command Reference](reference.md) - All commands
- [Migration Guide](migration.md) - Extract APEX to separate repo
- [Getting Started](getting-started.md) - Quick start guide
