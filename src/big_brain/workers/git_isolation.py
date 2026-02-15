"""APEX Git Isolation — worktree management for parallel workers."""

from __future__ import annotations

import asyncio
import logging
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from big_brain.config import config

logger = logging.getLogger(__name__)


@dataclass
class MergeResult:
    """Result of merging worker worktrees back into the main branch."""

    success: bool
    merged_files: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    error: str | None = None


async def _run_git(
    *args: str,
    cwd: str | Path | None = None,
    timeout: int = 30,
) -> tuple[int, str, str]:
    """Run a git command asynchronously.

    Returns:
        Tuple of (return_code, stdout, stderr).
    """
    proc = await asyncio.create_subprocess_exec(
        "git", *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=cwd,
    )
    stdout_bytes, stderr_bytes = await asyncio.wait_for(
        proc.communicate(), timeout=timeout
    )
    return (
        proc.returncode,
        stdout_bytes.decode("utf-8", errors="replace").strip(),
        stderr_bytes.decode("utf-8", errors="replace").strip(),
    )


async def create_worktree(workspace: str, subtask_id: int) -> str:
    """Create a git worktree for isolated worker execution.

    Args:
        workspace: Root workspace path (main repo).
        subtask_id: Subtask identifier (used in branch/dir name).

    Returns:
        Absolute path to the new worktree directory.

    Raises:
        RuntimeError: If git worktree creation fails.
    """
    branch_name = f"apex/subtask-{subtask_id}"
    worktree_path = str(Path(workspace) / f".apex-worktree-{subtask_id}")

    logger.info("Creating worktree for subtask %d: branch=%s, path=%s", subtask_id, branch_name, worktree_path)

    # Delete stale branch from previous attempt
    try:
        await _run_git("branch", "-D", branch_name, cwd=workspace)
        logger.debug("Deleted stale branch %s from previous attempt", branch_name)
    except Exception:
        pass  # Branch doesn't exist, that's fine

    # Clean up any existing worktree directory
    if Path(worktree_path).exists():
        shutil.rmtree(worktree_path)
        logger.debug("Removed stale worktree directory %s", worktree_path)

    # Create fresh branch from HEAD
    rc, _, stderr = await _run_git(
        "branch", branch_name, "HEAD",
        cwd=workspace,
    )
    if rc != 0:
        raise RuntimeError(f"Failed to create branch {branch_name}: {stderr}")
    logger.debug("Branch %s created", branch_name)

    # Create worktree
    rc, _, stderr = await _run_git(
        "worktree", "add", worktree_path, branch_name,
        cwd=workspace,
    )
    if rc != 0 and "already exists" not in stderr:
        raise RuntimeError(f"Failed to create worktree at {worktree_path}: {stderr}")
    logger.debug("Worktree created at %s", worktree_path)

    # Add worktree to safe.directory to ensure git trusts it
    await _run_git("config", "--global", "--add", "safe.directory", worktree_path, cwd=workspace)
    logger.debug("Added %s to safe.directory", worktree_path)

    # Initialize git config in worktree (required for commits)
    # Get user config from main repo
    rc_email, email, _ = await _run_git("config", "user.email", cwd=workspace)
    rc_name, name, _ = await _run_git("config", "user.name", cwd=workspace)
    
    if rc_email == 0 and email:
        await _run_git("config", "user.email", email, cwd=worktree_path)
        logger.debug("Set user.email=%s in worktree", email)
    else:
        # Fallback to configured default
        await _run_git("config", "user.email", config.git_user_email, cwd=worktree_path)
        logger.debug("Set default user.email in worktree: %s", config.git_user_email)

    if rc_name == 0 and name:
        await _run_git("config", "user.name", name, cwd=worktree_path)
        logger.debug("Set user.name=%s in worktree", name)
    else:
        # Fallback to configured default
        await _run_git("config", "user.name", config.git_user_name, cwd=worktree_path)
        logger.debug("Set default user.name in worktree: %s", config.git_user_name)

    # Verify git is accessible in worktree
    rc_verify, stdout_verify, stderr_verify = await _run_git("rev-parse", "--git-dir", cwd=worktree_path)
    if rc_verify == 0:
        logger.info("✓ Git verified in worktree: %s", stdout_verify)
    else:
        logger.warning("⚠ Git verification failed in worktree: %s", stderr_verify)

    logger.info("Created worktree for subtask %d at %s", subtask_id, worktree_path)
    return worktree_path


async def cleanup_worktree(worktree_path: str, workspace: str) -> None:
    """Remove a worktree and its branch.

    Args:
        worktree_path: Path to the worktree to remove.
        workspace: Root workspace path for git commands.
    """
    wt = Path(worktree_path)
    
    logger.info("🧹 Cleaning up worktree: %s", worktree_path)

    # Remove worktree
    rc, stdout, stderr = await _run_git("worktree", "remove", "--force", worktree_path, cwd=workspace)
    if rc != 0:
        logger.warning("⚠ git worktree remove failed for %s: %s", worktree_path, stderr)
        # Fallback: remove directory manually
        if wt.exists():
            logger.info("🗑️ Manually removing worktree directory: %s", worktree_path)
            shutil.rmtree(wt, ignore_errors=True)
            logger.info("✓ Manually removed worktree directory: %s", worktree_path)
    else:
        logger.info("✓ Git worktree removed: %s", worktree_path)

    # Prune stale worktree refs
    rc_prune, _, stderr_prune = await _run_git("worktree", "prune", cwd=workspace)
    if rc_prune == 0:
        logger.debug("✓ Pruned stale worktree refs")
    else:
        logger.warning("⚠ Failed to prune worktree refs: %s", stderr_prune)

    logger.info("✅ Cleaned up worktree %s", worktree_path)


async def cleanup_all_worktrees(workspace: str) -> None:
    """Remove all stale apex worktrees. Call on startup and on task failure."""
    logger.info("🧹 Cleaning up all stale apex worktrees...")
    rc, stdout, _ = await _run_git("worktree", "list", "--porcelain", cwd=workspace)
    if rc == 0:
        for line in stdout.split("\n"):
            if line.startswith("worktree ") and ".apex-worktree" in line:
                wt_path = line.split(" ", 1)[1]
                try:
                    await cleanup_worktree(wt_path, workspace)
                except Exception as e:
                    logger.warning("Failed to cleanup worktree %s: %s", wt_path, e)
    # Prune any stale refs
    await _run_git("worktree", "prune", cwd=workspace)
    # Also clean up stale branches
    rc_branches, branches_out, _ = await _run_git("branch", "--list", "apex/subtask-*", cwd=workspace)
    if rc_branches == 0 and branches_out.strip():
        for branch_line in branches_out.split("\n"):
            branch = branch_line.strip().lstrip("* ")
            if branch:
                await _run_git("branch", "-D", branch, cwd=workspace)
                logger.debug("Deleted stale branch: %s", branch)
    logger.info("✅ Stale worktree cleanup complete")


async def get_diff(worktree_path: str) -> str:
    """Get the git diff of changes in a worktree.

    Args:
        worktree_path: Path to the worktree.

    Returns:
        Unified diff string.
    """
    rc, stdout, stderr = await _run_git("diff", "HEAD", cwd=worktree_path)
    if rc != 0:
        logger.warning("git diff failed in %s: %s", worktree_path, stderr)
        # Try git status to debug
        rc_status, stdout_status, stderr_status = await _run_git("status", cwd=worktree_path)
        logger.debug("git status in %s: rc=%d, stdout=%s, stderr=%s", worktree_path, rc_status, stdout_status, stderr_status)
        return ""
    logger.debug("git diff in %s returned %d lines", worktree_path, len(stdout.split("\n")))
    return stdout


async def get_changed_files(worktree_path: str) -> list[str]:
    """Get list of changed files in a worktree.

    Args:
        worktree_path: Path to the worktree.

    Returns:
        List of relative file paths that were modified.
    """
    # First check git status to debug
    rc_status, stdout_status, stderr_status = await _run_git("status", "--short", cwd=worktree_path)
    logger.debug("git status --short in %s: rc=%d\nstdout=%s\nstderr=%s", worktree_path, rc_status, stdout_status, stderr_status)
    
    rc, stdout, stderr = await _run_git(
        "diff", "--name-only", "HEAD", cwd=worktree_path
    )
    if rc != 0:
        logger.warning("git diff --name-only failed in %s: %s", worktree_path, stderr)
        # Try to get untracked files
        rc_untracked, stdout_untracked, _ = await _run_git(
            "ls-files", "--others", "--exclude-standard", cwd=worktree_path
        )
        if rc_untracked == 0:
            untracked = [f for f in stdout_untracked.split("\n") if f.strip()]
            logger.info("Found %d untracked files in %s", len(untracked), worktree_path)
            return untracked
        return []
    
    changed = [f for f in stdout.split("\n") if f.strip()]
    logger.info("Found %d changed files in %s", len(changed), worktree_path)
    return changed


async def copy_worktree_files(workspace_path: str, worktrees: dict[str, str]) -> dict[str, list[str]]:
    """Copy changed files from worktrees back to workspace without git operations.
    
    This replaces the merge-then-commit pattern with copy-then-commit:
    - Gets changed files from each worktree using git diff
    - Copies those files to the workspace using shutil
    - Does NOT commit or merge anything
    - Returns dict mapping worktree_id to list of copied files
    
    Args:
        workspace_path: Root workspace path (main repo).
        worktrees: Dict mapping worktree_id to worktree_path.
    
    Returns:
        Dict mapping worktree_id to list of copied file paths.
    """
    copied_files_by_worktree: dict[str, list[str]] = {}
    
    for worktree_id, worktree_path in worktrees.items():
        logger.info("Copying files from worktree %s: %s", worktree_id, worktree_path)
        
        # Get changed files using git diff (tracked/staged changes)
        rc, stdout, stderr = await _run_git(
            "diff", "--name-only", "HEAD", cwd=worktree_path
        )
        
        changed_files = []
        if rc == 0:
            changed_files = [f for f in stdout.split("\n") if f.strip()]
            logger.debug("Found %d tracked changes in %s", len(changed_files), worktree_path)
        else:
            logger.warning("git diff --name-only failed in %s: %s", worktree_path, stderr)
        
        # ALWAYS check for untracked files (new files created by worker)
        rc_untracked, stdout_untracked, stderr_untracked = await _run_git(
            "ls-files", "--others", "--exclude-standard", cwd=worktree_path
        )
        
        untracked_files = []
        if rc_untracked == 0:
            untracked_files = [f for f in stdout_untracked.split("\n") if f.strip()]
            logger.debug("Found %d untracked files in %s", len(untracked_files), worktree_path)
        else:
            logger.warning("git ls-files --others failed in %s: %s", worktree_path, stderr_untracked)
        
        # Combine tracked and untracked files, removing duplicates
        all_changed_files = list(set(changed_files + untracked_files))
        
        if not all_changed_files:
            logger.info("No changed files in worktree %s", worktree_id)
            copied_files_by_worktree[worktree_id] = []
            continue
        
        logger.info("Found %d total changed files in worktree %s (tracked: %d, untracked: %d)",
                    len(all_changed_files), worktree_id, len(changed_files), len(untracked_files))
        
        # Copy each file from worktree to workspace
        copied_files: list[str] = []
        for file_path in all_changed_files:
            src = Path(worktree_path) / file_path
            dst = Path(workspace_path) / file_path
            
            if not src.exists():
                logger.warning("Source file does not exist: %s", src)
                continue
            
            # Create parent directories if needed
            dst.parent.mkdir(parents=True, exist_ok=True)
            
            # Copy file preserving metadata
            shutil.copy2(src, dst)
            copied_files.append(file_path)
            logger.debug("Copied: %s -> %s", src, dst)
        
        copied_files_by_worktree[worktree_id] = copied_files
        logger.info("✓ Copied %d files from worktree %s", len(copied_files), worktree_id)
    
    return copied_files_by_worktree


async def merge_worktrees(
    workspace: str,
    worktree_paths: list[str],
) -> MergeResult:
    """Merge all worktree changes back into the main branch.

    Merges each worktree's branch sequentially. On conflict, records
    the conflict but continues with remaining worktrees.

    Args:
        workspace: Root workspace path (main repo).
        worktree_paths: List of worktree paths to merge.

    Returns:
        MergeResult with merged files and any conflicts.
    """
    all_merged_files: list[str] = []
    all_conflicts: list[str] = []

    for wt_path in worktree_paths:
        logger.info("Processing worktree: %s", wt_path)
        
        # Check status before commit
        rc_status, stdout_status, stderr_status = await _run_git("status", "--short", cwd=wt_path)
        if rc_status != 0:
            logger.error("git status failed in %s: %s", wt_path, stderr_status)
            all_conflicts.append(f"Failed to check status in {wt_path}: {stderr_status}")
            continue
        
        logger.debug("Status before commit in %s:\n%s", wt_path, stdout_status)
        
        # Check if there are any changes to commit
        if not stdout_status.strip():
            logger.info("No changes in worktree %s, skipping commit", wt_path)
            continue
        
        # Stage all changes
        rc_add, stdout_add, stderr_add = await _run_git("add", "-A", cwd=wt_path)
        if rc_add != 0:
            logger.error("git add failed in %s: %s", wt_path, stderr_add)
            all_conflicts.append(f"Failed to stage changes in {wt_path}: {stderr_add}")
            continue
        
        logger.debug("git add -A in %s: rc=%d, stderr=%s", wt_path, rc_add, stderr_add)
        
        # Verify changes are staged
        rc_staged, stdout_staged, _ = await _run_git("diff", "--cached", "--name-only", cwd=wt_path)
        if rc_staged == 0 and stdout_staged.strip():
            staged_files = [f for f in stdout_staged.split("\n") if f.strip()]
            logger.info("Staged %d files in %s: %s", len(staged_files), wt_path, staged_files[:5])
        else:
            logger.warning("No staged changes in %s after git add", wt_path)
            continue
        
        # Commit changes
        rc_commit, stdout_commit, stderr_commit = await _run_git(
            "commit", "-m", f"apex: worker changes from {Path(wt_path).name}",
            cwd=wt_path,
        )
        
        if rc_commit != 0:
            if "nothing to commit" in stderr_commit.lower() or "nothing to commit" in stdout_commit.lower():
                logger.info("No changes to commit in %s", wt_path)
                continue
            else:
                logger.error("git commit failed in %s: stdout=%s, stderr=%s", wt_path, stdout_commit, stderr_commit)
                all_conflicts.append(f"Failed to commit in {wt_path}: {stderr_commit}")
                continue
        
        logger.info("✓ Committed changes in %s: %s", wt_path, stdout_commit or stderr_commit)

        # Determine the branch name
        rc_branch, branch, stderr_branch = await _run_git("rev-parse", "--abbrev-ref", "HEAD", cwd=wt_path)
        if rc_branch != 0 or not branch:
            logger.error("Could not determine branch for worktree %s: %s", wt_path, stderr_branch)
            all_conflicts.append(f"Failed to get branch name for {wt_path}")
            continue
        
        logger.info("Merging branch %s from worktree %s", branch, wt_path)

        # Merge into main workspace
        rc_merge, stdout_merge, stderr_merge = await _run_git("merge", "--no-ff", branch, cwd=workspace)

        if rc_merge != 0:
            if "CONFLICT" in stderr_merge or "CONFLICT" in stdout_merge:
                all_conflicts.append(f"Merge conflict from {branch}: {stderr_merge}")
                # Abort the failed merge
                await _run_git("merge", "--abort", cwd=workspace)
                logger.warning("Merge conflict from branch %s", branch)
            else:
                all_conflicts.append(f"Merge failed from {branch}: {stderr_merge}")
                await _run_git("merge", "--abort", cwd=workspace)
                logger.error("Merge failed from branch %s: %s", branch, stderr_merge)
        else:
            # Get files that were merged
            changed = await get_changed_files(workspace)
            all_merged_files.extend(changed)
            logger.info("✓ Merged branch %s successfully with %d files", branch, len(changed))

    # Cleanup all worktrees
    for wt_path in worktree_paths:
        await cleanup_worktree(wt_path, workspace)

    return MergeResult(
        success=len(all_conflicts) == 0,
        merged_files=list(set(all_merged_files)),
        conflicts=all_conflicts,
    )
