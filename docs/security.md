# Security Guidelines

APEX is designed with security as a core principle. This document outlines the security mechanisms that prevent APEX from modifying its own code and ensure isolation between the orchestrator and worker execution environments.

---

## Core Principle

**APEX NEVER modifies its own code.** All changes are restricted to the workspace project being orchestrated.

---

## Security Layers

### 1. Worktree Isolation

**What**: Workers execute in isolated git worktrees, not the container root.

**Implementation**:
```python
# git_isolation.py:64
worktree_path = str(Path(workspace) / f".apex-worktree-{subtask_id}")
```

**Protection**:
- Workers run in `/workspace/.apex-worktree-{id}` (inside workspace)
- **NOT** in `/.apex-worktree-{id}` (container root)
- Workers cannot navigate to `/app/big_brain/` (APEX code)

**Verification**:
```bash
# Check worktree location in logs
docker logs orchestrator-brain | grep "Created worktree"
# Expected: "Created worktree at /workspace/.apex-worktree-*"
# NOT: "Created worktree at /.apex-worktree-*"
```

---

### 2. Read-Only APEX Code Mount

**What**: APEX code is mounted as read-only in the Docker container.

**Implementation**:
```yaml
# docker-compose.yaml:62
volumes:
  - ./src/big_brain:/app/big_brain:ro  # Read-Only
```

**Protection**:
- Changes to `/app/big_brain/` are **impossible** at runtime
- Even if a worker tries to modify APEX code, it will fail with "Read-only file system"

**Verification**:
```bash
# Try to write to APEX code directory
docker exec orchestrator-brain touch /app/big_brain/test.txt
# Expected: "Read-only file system" error
```

---

### 3. MCP Path Validation

**What**: MCP server tools validate all file paths before access.

**Implementation**:
```typescript
// fs.ts:13-17
export function readFileAbs(absPath: string): string {
  const normalized = path.resolve(absPath);
  if (!normalized.startsWith(CONFIG.root)) {
    throw new Error(`Access denied: ${absPath} is outside workspace`);
  }
  // ... read file
}
```

**Protection**:
- MCP tools can only access files inside `/workspace`
- Cannot read `/app/big_brain/config.py` or other APEX code
- Path traversal attacks (`../../../app/big_brain`) are blocked

**Verification**:
```bash
# Try to read APEX code via MCP
curl -X POST http://localhost:7351/mcp -H "Content-Type: application/json" -d '{
  "jsonrpc": "2.0",
  "method": "tools/call",
  "params": {
    "name": "readFileAbs",
    "arguments": {"path": "/app/big_brain/config.py"}
  },
  "id": 1
}'
# Expected: "Access denied: ... is outside workspace"
```

---

### 4. Configuration-Based Paths

**What**: All workspace paths use `config.workspace_root`, not hardcoded paths.

**Implementation**:
```python
# tasks.py:347, 440
from big_brain.config import config
workspace = Path(config.workspace_root)  # NOT hardcoded
```

**Protection**:
- Ensures consistency across all path operations
- Prevents accidental access to wrong directories
- Easier to change workspace location if needed

---

### 5. Post-Execution Change Filtering

**What**: Changes to `apex/` and `.claude/` directories are filtered out.

**Implementation**:
```python
# openhands_worker.py:276-283
filtered = [
    f for f in changed
    if not f.startswith("apex/") and f != "apex"
    and not f.startswith(".claude/")
]
```

**Note**: This is **detection**, not prevention. Workers can still modify these files, but changes are not reported or committed.

**Why Last Line of Defense**: The previous 4 layers should prevent access entirely. This filter catches any edge cases.

---

## Environment Variables Security

### API Keys

**Protection**:
- Use `APEX_OPENROUTER_API_KEY` prefix to avoid conflicts with project keys
- Never commit `.env` files
- API keys are **NOT** exposed to worker containers

**Best Practices**:
```bash
# ✅ Good: APEX-specific prefix
export APEX_OPENROUTER_API_KEY="sk-or-..."

# ❌ Bad: Generic name (conflicts with project)
export OPENROUTER_API_KEY="sk-or-..."
```

---

## Container Security

### Network Isolation

All services run in an isolated Docker network:
```yaml
networks:
  orchestrator:
    driver: bridge
```

**Protection**:
- Services can only communicate within the `orchestrator` network
- No direct access to host network
- Port exposure is explicit (`:7350`, `:7351`, `:7352`, `:7353`)

### No Privileged Containers

**Protection**:
- No `privileged: true` flags
- No `--cap-add` capabilities
- Standard user permissions

---

## RAG Exclusion

**What**: APEX directories are excluded from RAG indexing.

**Implementation**:
```python
# indexer.py:68
exclude_dirs = {..., 'apex', '.claude'}
```

**Protection**:
- APEX code is not indexed into Qdrant
- Workers cannot discover APEX internals via RAG search
- Reduces context pollution

---

## File Path Validation

**What**: All file paths are validated before plan creation.

**Implementation**:
```python
# validation.py:180-231
def validate_file_paths(files: list[str], workspace: Path) -> tuple[bool, list[str]]:
    # Check for ".." and absolute paths
    # Ensure paths are within workspace
```

**Protection**:
- Validates paths during decompose phase
- Rejects plans with suspicious paths
- Prevents path traversal in subtask definitions

---

## Security Checklist

Before deploying APEX:

- [ ] Verify worktree location: `/workspace/.apex-worktree-*` (not `/.apex-worktree-*`)
- [ ] Confirm APEX code mount is `:ro` (read-only)
- [ ] Test MCP path validation rejects `/app/big_brain/*`
- [ ] Ensure `config.workspace_root` is used (no hardcoded paths)
- [ ] Check `.env` is gitignored
- [ ] Verify no `privileged: true` in docker-compose.yaml
- [ ] Confirm `apex/` is in RAG exclude_dirs

---

## Incident Response

If you suspect APEX modified its own code:

1. **Check git status in APEX directory**:
   ```bash
   cd apex
   git status
   # Should show no changes in src/big_brain/
   ```

2. **Review Docker logs**:
   ```bash
   docker logs orchestrator-brain | grep -i "error\|warning\|apex"
   ```

3. **Inspect worktree location**:
   ```bash
   docker exec orchestrator-brain ls -la /.apex-worktree-* 2>/dev/null
   # Should return "No such file or directory"

   docker exec orchestrator-brain ls -la /workspace/.apex-worktree-* 2>/dev/null
   # Should list worktrees (if any exist)
   ```

4. **Verify read-only mount**:
   ```bash
   docker inspect orchestrator-brain | jq '.[0].Mounts[] | select(.Destination=="/app/big_brain")'
   # "Mode" should be "ro"
   ```

---

## Reporting Security Issues

If you discover a security vulnerability:

1. **Do NOT** open a public issue
2. Email the maintainers directly (contact in README)
3. Include:
   - Description of the vulnerability
   - Steps to reproduce
   - Potential impact
   - Suggested fix (if any)

We will respond within 48 hours and work on a fix.

---

## Future Enhancements

Potential security improvements:

- **Chroot/namespace isolation**: Run workers in separate namespaces
- **Runtime file access monitoring**: Wrapper for OpenHands FileEditorTool
- **Audit logging**: Track all file operations
- **Signed commits**: Verify APEX commits with GPG
- **Secret scanning**: Prevent committing sensitive files (.env, credentials.json)
