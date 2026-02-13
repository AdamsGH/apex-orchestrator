# 📊 Graph Editor Reference Guide

> **Last Updated**: 2026-02-12
> **Status**: ✅ Phase 1-3 Complete
> **Audience**: Developers, task managers, end users

## Overview

The Graph Editor is a comprehensive tool for reviewing, editing, and optimizing task decomposition plans before execution. It provides an intuitive interface for managing subtasks, reorganizing execution waves, and leveraging AI suggestions to improve plan quality.

### Key Features

- 🎯 **SubTaskModal** — Edit subtasks with 3 tabs (Edit, Validation, Details)
- 🌊 **WaveReorganizer** — Drag & drop wave reorganization with auto-optimize
- ⌨️ **Keyboard Shortcuts** — 12 shortcuts for efficient workflow
- ⚡ **Optimistic Updates** — Instant UI feedback with automatic rollback
- 🤖 **AI Suggestions** — 4 types of suggestions (fix_deps, optimize_waves, split, merge)
- ↩️ **Undo/Redo** — Full edit history with 50-entry stack
- ✅ **Validation Preview** — Real-time validation of your changes

## Quick Start

### Step 1: Create a Task with Review

```bash
curl -X POST http://localhost:7352/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "description": "Your task description",
    "require_review": true
  }'
```

### Step 2: Wait for Decomposition

The task will be analyzed and decomposed into subtasks (typically 3-5 seconds).

### Step 3: Access Graph Editor

Once decomposition is complete, the task status becomes `REVIEWING`. You'll see:
- **ReviewPanel** (top-right) — Shows task summary and action buttons
- **Graph Visualization** — Shows subtasks and dependencies
- **Edit Plan Button** — Opens the SubTaskModal

### Step 4: Review and Edit (Optional)

1. Press `Cmd+Shift+E` / `Ctrl+Shift+E` to open SubTaskModal
2. Review subtasks in the Edit tab
3. Check validation in the Validation tab
4. Make changes as needed

### Step 5: Approve or Reject

- **Approve**: Click "Approve & Execute" → status=EXECUTING, graph continues
- **Reject**: Click "Reject Plan" → status=FAILED, provide feedback

## Keyboard Shortcuts

| Shortcut | macOS | Windows/Linux | Action |
|----------|-------|---------------|--------|
| Save | `Cmd+S` | `Ctrl+S` | Save all pending changes |
| Undo | `Cmd+Z` | `Ctrl+Z` | Undo last action |
| Redo | `Cmd+Shift+Z` | `Ctrl+Shift+Z` | Redo last undone action |
| Close Modal | `Escape` | `Escape` | Close current modal |
| Approve Plan | `Cmd+Enter` | `Ctrl+Enter` | Approve and execute plan |
| Open SubTaskModal | `Cmd+Shift+E` | `Ctrl+Shift+E` | Edit subtasks |
| Open WaveReorganizer | `Cmd+Shift+R` | `Ctrl+Shift+R` | Reorganize execution waves |
| Auto-Optimize | `Cmd+Shift+A` | `Ctrl+Shift+A` | Auto-optimize waves |
| Get AI Suggestions | `Cmd+Shift+S` | `Ctrl+Shift+S` | Get AI suggestions |
| Show Validation | `Cmd+Shift+V` | `Ctrl+Shift+V` | Show validation preview |
| Show Help | `Cmd+Shift+H` | `Ctrl+Shift+H` | Show keyboard shortcuts |
| Undo Last | `Cmd+Shift+U` | `Ctrl+Shift+U` | Undo last change |

## API Reference

### Core Endpoints

**Create Task**:
```bash
POST /tasks/
{
  "description": "Task description",
  "require_review": true  # Optional, defaults to ENABLE_REVIEW_MODE
}
```

**Get Task Status**:
```bash
GET /tasks/{id}
GET /tasks/  # List all tasks
```

**Get Graph Data**:
```bash
GET /graph/{id}
# Returns: subtasks, waves, validation data, metrics
```

### Review Endpoints

**Update Subtask**:
```bash
PUT /tasks/{id}/subtasks/{subtask_id}
{
  "description": "...",
  "files": ["file1.py", "file2.py"],
  "read_files": ["config.py"],
  "depends_on": [1, 2],
  "model": "haiku"
}
```

**Create Subtask**:
```bash
POST /tasks/{id}/subtasks
{
  "description": "New subtask",
  "files": ["file.py"],
  "read_files": [],
  "depends_on": [],
  "model": "haiku"
}
```

**Delete Subtask**:
```bash
DELETE /tasks/{id}/subtasks/{subtask_id}
```

**Reorganize Waves**:
```bash
PUT /tasks/{id}/waves
{
  "waves": [
    {"subtask_ids": [1, 2]},
    {"subtask_ids": [3, 4]},
    {"subtask_ids": [5]}
  ]
}
```

**Approve/Reject Plan**:
```bash
POST /tasks/{id}/approve
{
  "approved": true,
  "reason": "Optional feedback"
}
```

**Get AI Suggestions**:
```bash
POST /tasks/{id}/suggestions
# Returns: fix_deps, optimize_waves, split, merge suggestions
```

## Configuration

### Environment Variables

```bash
# Review mode control (default: true)
ENABLE_REVIEW_MODE=true

# Per-task override
POST /tasks/ {"require_review": true}   # Force review
POST /tasks/ {"require_review": false}  # Skip review
POST /tasks/ {}                         # Use global config
```

## Editing Subtasks

### Edit Tab

1. Click "Edit Plan" or press `Cmd+Shift+E` / `Ctrl+Shift+E`
2. **Add Subtask**: Click "Add Subtask" button
3. **Edit Subtask**: Click on a subtask to edit
4. **Delete Subtask**: Click delete icon (🗑️)
5. **Reorder**: Drag subtasks by handle (⋮⋮)
6. **Save**: Press `Cmd+S` / `Ctrl+S`

### Validation Tab

- Shows all validation errors and warnings
- Click on an error to navigate to the subtask
- Validation updates in real-time as you edit

### Details Tab

- View read-only metadata about each subtask
- ID, creation time, wave, dependencies, files, model

## Reorganizing Waves

### Understanding Waves

Waves are execution phases:
- **Wave 1**: Executes first (no dependencies)
- **Wave 2**: Executes after Wave 1 completes
- Subtasks within a wave execute in parallel

### Reorganizing

1. Press `Cmd+Shift+R` / `Ctrl+Shift+R` to open WaveReorganizer
2. Drag subtasks between waves
3. Check parallelism score (higher = better)
4. Click "Save" to persist changes

### Auto-Optimize

1. Click "Auto-Optimize" button
2. Watch the optimization animation
3. Verify the new parallelism score
4. Click "Save" to accept

## AI Suggestions

### Getting Suggestions

Press `Cmd+Shift+S` / `Ctrl+Shift+S` to open SuggestionsPreview modal.

### Suggestion Types

| Type | Purpose | Example |
|------|---------|---------|
| **fix_deps** | Auto-fix dependency issues | Detects missing dependencies |
| **optimize_waves** | Optimize parallelism | Reorganizes subtasks to waves |
| **split** | Split large subtasks | Breaks down complex tasks |
| **merge** | Merge related subtasks | Combines related tasks |

### Applying Suggestions

1. Review each suggestion
2. Click "Apply" to accept
3. Changes appear in the UI immediately
4. Click "Dismiss" to skip
5. Use `Cmd+Z` / `Ctrl+Z` to undo if needed

## Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| Modal won't open | Ensure task is in REVIEWING status |
| Drag & drop doesn't work | Try refreshing the page |
| Shortcuts don't work | Click inside the modal to ensure focus |
| Changes don't save | Check network connection, try again |
| Validation errors persist | Review error details, fix the issue |

### Validation Errors

| Error | Cause | Fix |
|-------|-------|-----|
| Circular dependency | A→B→A | Reorder dependencies |
| Invalid dependency | Depends on non-existent ID | Fix dependency ID |
| File conflict | Two subtasks modify same file | Reorder to different waves |
| Missing dependency | Should depend on another | Add dependency |
| Invalid file path | Path contains `..` or is absolute | Use relative paths |

## Known Limitations

1. **Editing only during REVIEWING phase** — Once execution starts, plan is locked
2. **Max 50 undo/redo entries** — History is per-modal, lost when modal closes
3. **Shortcuts require ReviewPanel visible** — Not available during execution
4. **No custom shortcut configuration** — Shortcuts are fixed (Phase 3)
5. **Validation is client-side** — Server-side validation happens on approve

## Best Practices

### Before Approving

- [ ] Review all subtasks
- [ ] Check validation (no errors)
- [ ] Verify dependencies are correct
- [ ] Check parallelism score (75%+)
- [ ] Review AI suggestions
- [ ] Test with a simple task first

### During Editing

- [ ] Use keyboard shortcuts for speed
- [ ] Validate after each change
- [ ] Use undo liberally
- [ ] Get AI suggestions for optimization
- [ ] Don't be afraid to experiment

### After Approving

- [ ] Monitor task execution
- [ ] Check for errors in logs
- [ ] Review results
- [ ] Provide feedback for improvements

## FAQ

**Q: Can I edit a task after it starts executing?**
A: No, editing is only available during the REVIEWING phase. Once execution starts, the plan is locked.

**Q: What happens if I reject a plan?**
A: The task is marked as FAILED. You can create a new task with a revised description.

**Q: Can I save changes without approving?**
A: Yes, changes are saved automatically. You can close the modal and reopen it later.

**Q: How long does decomposition take?**
A: Typically 3-5 seconds for simple tasks, up to 30 seconds for complex tasks.

**Q: Can I add/delete/reorder subtasks?**
A: Yes, all operations are supported in the Edit tab.

**Q: What's the parallelism score?**
A: It indicates how well subtasks are distributed (0-100%). Higher is better.

**Q: How accurate are AI suggestions?**
A: Very accurate for dependency fixes and wave optimization. Review before applying.

**Q: Can I undo changes?**
A: Yes, use `Cmd+Z` / `Ctrl+Z` to undo (up to 50 entries per modal).

## Future Enhancements

- Configurable checkpointer type (SQLite/Redis/Postgres/Memory)
- Custom keyboard shortcuts
- Multi-repo support
- Skills editing through UI
- Batch processing
- Rollback on errors
- Advanced scheduling

---

**Status**: ✅ Phase 1-3 Complete — All features implemented, tested, and documented
**Last Updated**: 2026-02-12
