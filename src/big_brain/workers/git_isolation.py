"""APEX Git Isolation — worktree management for parallel workers."""

from __future__ import annotations

import asyncio
import logging
import shutil
from dataclasses import dataclass, field
from pathlib import Path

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
    worktree_path = str(Path(workspace).parent / f".apex-worktree-{subtask_id}")

    # Create branch from current HEAD
    rc, _, stderr = await _run_git(
        "branch", branch_name, "HEAD",
        cwd=workspace,
    )
    if rc != 0 and "already exists" not in stderr:
        raise RuntimeError(f"Failed to create branch {branch_name}: {stderr}")

    # Create worktree
    rc, _, stderr = await _run_git(
        "worktree", "add", worktree_path, branch_name,
        cwd=workspace,
    )
    if rc != 0 and "already exists" not in stderr:
        raise RuntimeError(f"Failed to create worktree at {worktree_path}: {stderr}")

    logger.info("Created worktree for subtask %d at %s", subtask_id, worktree_path)
    return worktree_path


async def cleanup_worktree(worktree_path: str, workspace: str) -> None:
    """Remove a worktree and its branch.

    Args:
        worktree_path: Path to the worktree to remove.
        workspace: Root workspace path for git commands.
    """
    wt = Path(worktree_path)

    # Remove worktree
    rc, _, stderr = await _run_git("worktree", "remove", "--force", worktree_path, cwd=workspace)
    if rc != 0:
        logger.warning("git worktree remove failed for %s: %s", worktree_path, stderr)
        # Fallback: remove directory manually
        if wt.exists():
            shutil.rmtree(wt, ignore_errors=True)

    # Prune stale worktree refs
    await _run_git("worktree", "prune", cwd=workspace)

    logger.debug("Cleaned up worktree %s", worktree_path)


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
        return ""
    return stdout


async def get_changed_files(worktree_path: str) -> list[str]:
    """Get list of changed files in a worktree.

    Args:
        worktree_path: Path to the worktree.

    Returns:
        List of relative file paths that were modified.
    """
    rc, stdout, stderr = await _run_git(
        "diff", "--name-only", "HEAD", cwd=worktree_path
    )
    if rc != 0:
        logger.warning("git diff --name-only failed in %s: %s", worktree_path, stderr)
        return []
    return [f for f in stdout.split("\n") if f.strip()]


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
        # Commit any uncommitted changes in the worktree
        await _run_git("add", "-A", cwd=wt_path)
        rc, _, _ = await _run_git(
            "commit", "-m", f"apex: worker changes from {Path(wt_path).name}",
            cwd=wt_path,
        )
        # rc != 0 is OK if there's nothing to commit

        # Determine the branch name
        _, branch, _ = await _run_git("rev-parse", "--abbrev-ref", "HEAD", cwd=wt_path)
        if not branch:
            logger.warning("Could not determine branch for worktree %s", wt_path)
            continue

        # Merge into main workspace
        rc, stdout, stderr = await _run_git("merge", "--no-ff", branch, cwd=workspace)

        if rc != 0:
            if "CONFLICT" in stderr or "CONFLICT" in stdout:
                all_conflicts.append(f"Merge conflict from {branch}: {stderr}")
                # Abort the failed merge
                await _run_git("merge", "--abort", cwd=workspace)
                logger.warning("Merge conflict from branch %s", branch)
            else:
                all_conflicts.append(f"Merge failed from {branch}: {stderr}")
                await _run_git("merge", "--abort", cwd=workspace)
                logger.error("Merge failed from branch %s: %s", branch, stderr)
        else:
            # Get files that were merged
            changed = await get_changed_files(workspace)
            all_merged_files.extend(changed)
            logger.info("Merged branch %s successfully", branch)

    # Cleanup all worktrees
    for wt_path in worktree_paths:
        await cleanup_worktree(wt_path, workspace)

    return MergeResult(
        success=len(all_conflicts) == 0,
        merged_files=list(set(all_merged_files)),
        conflicts=all_conflicts,
    )
