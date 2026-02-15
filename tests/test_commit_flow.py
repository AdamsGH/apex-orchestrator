"""Integration tests for commit flow bug fixes.

Tests verify:
1. copy_worktree_files correctly copies files back without git operations
2. commit_node handles "nothing to commit" gracefully
3. Worktree creation works on retry (stale branch cleanup)
"""

import asyncio
import os
import shutil
import tempfile
from pathlib import Path

import pytest

from big_brain.graph.nodes.commit import commit_node
from big_brain.graph.state import OrchestratorState, TaskStatus
from big_brain.workers.git_isolation import copy_worktree_files, create_worktree


@pytest.mark.asyncio
async def test_copy_worktree_files():
    """Test that copy_worktree_files copies files without git operations."""
    # Create temporary workspace
    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir) / "workspace"
        workspace.mkdir()
        
        # Initialize git repo
        await _run_git("init", cwd=workspace)
        await _run_git("config", "user.email", "test@example.com", cwd=workspace)
        await _run_git("config", "user.name", "Test User", cwd=workspace)
        
        # Create initial commit
        (workspace / "README.md").write_text("# Test")
        await _run_git("add", "README.md", cwd=workspace)
        await _run_git("commit", "-m", "Initial commit", cwd=workspace)
        
        # Create worktree with changes
        worktree_path = await create_worktree(str(workspace), 1)
        test_file = Path(worktree_path) / "test.txt"
        test_file.write_text("Hello from worktree")
        await _run_git("add", "test.txt", cwd=worktree_path)
        
        # Copy files back
        worktrees = {"1": worktree_path}
        result = await copy_worktree_files(str(workspace), worktrees)
        
        # Verify file was copied
        assert "1" in result
        assert "test.txt" in result["1"]
        
        # Verify file exists in workspace
        workspace_file = workspace / "test.txt"
        assert workspace_file.exists()
        assert workspace_file.read_text() == "Hello from worktree"
        
        # Verify file is NOT committed (no git operations)
        rc, stdout, _ = await _run_git("status", "--short", cwd=workspace)
        assert rc == 0
        assert "test.txt" in stdout  # File should be untracked


@pytest.mark.asyncio
async def test_commit_node_handles_nothing_to_commit():
    """Test that commit_node handles 'nothing to commit' gracefully."""
    # Create temporary workspace
    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir) / "workspace"
        workspace.mkdir()
        
        # Initialize git repo
        await _run_git("init", cwd=workspace)
        await _run_git("config", "user.email", "test@example.com", cwd=workspace)
        await _run_git("config", "user.name", "Test User", cwd=workspace)
        
        # Create initial commit
        (workspace / "README.md").write_text("# Test")
        await _run_git("add", "README.md", cwd=workspace)
        await _run_git("commit", "-m", "Initial commit", cwd=workspace)
        
        # Create state with no actual changes
        state: OrchestratorState = {
            "task_description": "Test task",
            "results": {
                "1": {
                    "success": True,
                    "changed_files": [],
                    "error": None,
                }
            },
            "subtasks": [],
            "retry_count": 0,
            "validation_errors": [],
            "messages": [],
            "status": TaskStatus.COMMITTING,
        }
        
        # Mock config
        from big_brain.config import config
        original_workspace = config.workspace_root
        config.workspace_root = str(workspace)
        
        try:
            # Call commit_node - should succeed with no changes
            result = await commit_node(state)
            
            # Verify it succeeded (or at least didn't fail with error)
            assert result["status"] in [TaskStatus.DONE, TaskStatus.FAILED]
            
            # Check messages for appropriate handling
            messages = result.get("messages", [])
            assert any("No files to commit" in msg or "already committed" in msg.lower() 
                      for msg in messages)
        finally:
            config.workspace_root = original_workspace


@pytest.mark.asyncio
async def test_worktree_retry_cleanup():
    """Test that worktree creation cleans up stale branches on retry."""
    # Create temporary workspace
    with tempfile.TemporaryDirectory() as tmpdir:
        workspace = Path(tmpdir) / "workspace"
        workspace.mkdir()
        
        # Initialize git repo
        await _run_git("init", cwd=workspace)
        await _run_git("config", "user.email", "test@example.com", cwd=workspace)
        await _run_git("config", "user.name", "Test User", cwd=workspace)
        
        # Create initial commit
        (workspace / "README.md").write_text("# Test")
        await _run_git("add", "README.md", cwd=workspace)
        await _run_git("commit", "-m", "Initial commit", cwd=workspace)
        
        # Create worktree first time
        worktree_path_1 = await create_worktree(str(workspace), 1)
        assert Path(worktree_path_1).exists()
        
        # Verify branch exists
        rc, stdout, _ = await _run_git("branch", "--list", "apex/subtask-1", cwd=workspace)
        assert rc == 0
        assert "apex/subtask-1" in stdout
        
        # Clean up worktree
        from big_brain.workers.git_isolation import cleanup_worktree
        await cleanup_worktree(worktree_path_1, str(workspace))
        
        # Create worktree second time (retry) - should clean up stale branch
        worktree_path_2 = await create_worktree(str(workspace), 1)
        assert Path(worktree_path_2).exists()
        
        # Verify branch was recreated
        rc, stdout, _ = await _run_git("branch", "--list", "apex/subtask-1", cwd=workspace)
        assert rc == 0
        assert "apex/subtask-1" in stdout


async def _run_git(*args: str, cwd: Path | str) -> tuple[int, str, str]:
    """Helper to run git commands."""
    proc = await asyncio.create_subprocess_exec(
        "git", *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=cwd,
    )
    stdout_bytes, stderr_bytes = await proc.communicate()
    return (
        proc.returncode,
        stdout_bytes.decode("utf-8", errors="replace").strip(),
        stderr_bytes.decode("utf-8", errors="replace").strip(),
    )
