# ============================================
# Orchestrator System
# ============================================

# Start Orchestrator system (Qdrant + MCP Server + API + UI)
orch-up *args:
    @echo "🚀 Starting Orchestrator system..."
    docker compose up -d {{args}}
    @echo "✅ Orchestrator system started"
    @echo "   Qdrant:  http://localhost:7350"
    @echo "   MCP:     http://localhost:7351"
    @echo "   API:     http://localhost:7352"
    @echo "   UI:      http://localhost:7353"

# Stop Orchestrator system
orch-down:
    @echo "🛑 Stopping Orchestrator system..."
    docker compose  down
    @echo "✅ Orchestrator system stopped"

# Show Orchestrator logs
orch-logs service='':
    #!/usr/bin/env bash
    if [ -z "{{service}}" ]; then
        echo "📋 Streaming Orchestrator logs..."
        docker compose logs -f
    else
        echo "📋 Streaming {{service}} logs..."
        docker compose logs -f {{service}}
    fi

# Run task in Orchestrator
orch-run TASK:
    @echo "🎯 Running task: {{TASK}}"
    docker compose exec orchestrator python -m big_brain "{{TASK}}"

# Show Orchestrator status
orch-status:
    @echo "📊 Orchestrator system status:"
    docker compose ps

# Index codebase for Context Engine
orch-index:
    @echo "🔍 Indexing codebase..."
    docker compose exec orchestrator python -m big_brain.context
    @echo "✅ Indexing complete"

# Setup git hooks for auto-indexing
setup-hooks:
    @echo "🔧 Setting up git hooks..."
    bash .git-hooks-setup.sh
    @echo "✅ Git hooks setup complete"

