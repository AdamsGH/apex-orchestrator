"""APEX API: git operations."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from big_brain.config import config
from big_brain.workers.git_isolation import _run_git
from big_brain.api.models import (
    GitStatusResponse,
    GitBranchResponse,
    GitDiffResponse,
    GitCommitResponse,
    GitFileChangeResponse,
    GitStashEntry,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/git", tags=["git"])


def _parse_status_porcelain(output: str) -> tuple[list[str], list[str], list[str]]:
    """Parse git status --porcelain output.

    Args:
        output: Output from git status --porcelain -b

    Returns:
        Tuple of (staged_files, unstaged_files, untracked_files)
    """
    staged, unstaged, untracked = [], [], []

    for line in output.split("\n"):
        if not line or line.startswith("##"):
            continue

        status_codes = line[:2]
        filepath = line[3:].strip()

        # First char: staged status, second char: unstaged status
        if status_codes[0] != " " and status_codes[0] != "?":
            staged.append(filepath)
        if status_codes[1] != " ":
            unstaged.append(filepath)
        if status_codes == "??":
            untracked.append(filepath)

    return staged, unstaged, untracked


async def _get_file_changes_with_stats(workspace: Path) -> list[GitFileChangeResponse]:
    """Get changed files with addition/deletion stats.

    Args:
        workspace: Path to workspace directory

    Returns:
        List of GitFileChangeResponse with file stats
    """
    # Get numstat for all changes
    rc, numstat, _ = await _run_git(
        "diff", "HEAD", "--numstat",
        cwd=workspace
    )

    if rc != 0:
        # No commits yet or no changes
        return []

    changes = []
    for line in numstat.split("\n"):
        if not line.strip():
            continue

        parts = line.split("\t")
        if len(parts) != 3:
            continue

        additions_str, deletions_str, filepath = parts

        # Handle binary files (marked with -)
        if additions_str == "-" and deletions_str == "-":
            changes.append(GitFileChangeResponse(
                path=filepath,
                status="modified",
                additions=0,
                deletions=0,
                binary=True,
            ))
            continue

        additions = int(additions_str) if additions_str != "-" else 0
        deletions = int(deletions_str) if deletions_str != "-" else 0

        # Determine status
        status = "modified"
        old_path = None

        if " => " in filepath:
            status = "renamed"
            # Parse "old_path => new_path"
            parts = filepath.split(" => ")
            if len(parts) == 2:
                old_path = parts[0].strip()
                filepath = parts[1].strip()

        changes.append(GitFileChangeResponse(
            path=filepath,
            status=status,
            additions=additions,
            deletions=deletions,
            binary=False,
            old_path=old_path,
        ))

    return changes


async def _get_ahead_behind_counts(workspace: Path, branch: str) -> tuple[int, int]:
    """Get ahead/behind counts compared to remote.

    Args:
        workspace: Path to workspace directory
        branch: Current branch name

    Returns:
        Tuple of (ahead, behind) commit counts
    """
    rc, output, _ = await _run_git(
        "rev-list", "--left-right", "--count",
        f"{branch}...@{{u}}",
        cwd=workspace
    )

    if rc != 0:
        # No upstream configured
        return 0, 0

    parts = output.strip().split("\t")
    if len(parts) == 2:
        try:
            return int(parts[0]), int(parts[1])
        except ValueError:
            return 0, 0

    return 0, 0


def _parse_commit_log(log_output: str) -> list[GitCommitResponse]:
    """Parse git log output into structured commits.

    Args:
        log_output: Output from git log with custom format

    Returns:
        List of GitCommitResponse with commit details
    """
    commits = []
    lines = log_output.split("\n")

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line or "|" not in line:
            i += 1
            continue

        parts = line.split("|")
        if len(parts) != 5:
            i += 1
            continue

        hash_full, hash_short, message, author, date = parts

        # Next line might be shortstat
        files_changed, insertions, deletions = 0, 0, 0
        if i + 1 < len(lines) and "changed" in lines[i + 1]:
            stats = lines[i + 1]
            # Parse: " 2 files changed, 10 insertions(+), 5 deletions(-)"
            if m := re.search(r"(\d+) file", stats):
                files_changed = int(m.group(1))
            if m := re.search(r"(\d+) insertion", stats):
                insertions = int(m.group(1))
            if m := re.search(r"(\d+) deletion", stats):
                deletions = int(m.group(1))
            i += 1  # Skip stats line

        commits.append(GitCommitResponse(
            hash=hash_full,
            short_hash=hash_short,
            message=message,
            author=author,
            date=date,
            files_changed=files_changed,
            insertions=insertions,
            deletions=deletions,
        ))

        i += 1

    return commits


@router.get("/status", response_model=GitStatusResponse)
async def get_git_status():
    """Get current git status for workspace.

    Returns:
        GitStatusResponse with current branch and changed files

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Get current branch
        rc, branch, stderr = await _run_git(
            "rev-parse", "--abbrev-ref", "HEAD",
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(500, f"Failed to get current branch: {stderr}")

        branch = branch.strip()

        # Get status --porcelain for file statuses
        rc, status_out, stderr = await _run_git(
            "status", "--porcelain", "-b",
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(500, f"Failed to get status: {stderr}")

        # Parse status output
        staged, unstaged, untracked = _parse_status_porcelain(status_out)

        # Get detailed file changes with stats
        changed_files = await _get_file_changes_with_stats(workspace)

        # Get ahead/behind counts
        ahead, behind = await _get_ahead_behind_counts(workspace, branch)

        return GitStatusResponse(
            current_branch=branch,
            changed_files=changed_files,
            staged_files=staged,
            unstaged_files=unstaged,
            untracked_files=untracked,
            ahead=ahead,
            behind=behind,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git status error: {e}", exc_info=True)
        raise HTTPException(500, f"Git status failed: {str(e)}")


@router.get("/diff/{file_path:path}", response_model=GitDiffResponse)
async def get_file_diff(file_path: str):
    """Get diff for a specific file.

    Args:
        file_path: Relative path to file from workspace root

    Returns:
        GitDiffResponse with unified diff

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Get unified diff
        rc, diff, stderr = await _run_git(
            "diff", "HEAD", "--", file_path,
            cwd=workspace
        )
        if rc != 0 and "does not have any commits" not in stderr:
            raise HTTPException(500, f"Failed to get diff: {stderr}")

        # Get numstat for additions/deletions
        rc, numstat, _ = await _run_git(
            "diff", "HEAD", "--numstat", "--", file_path,
            cwd=workspace
        )

        additions, deletions = 0, 0
        if numstat:
            parts = numstat.split("\t")
            if len(parts) >= 2:
                additions = int(parts[0]) if parts[0] != "-" else 0
                deletions = int(parts[1]) if parts[1] != "-" else 0

        return GitDiffResponse(
            file_path=file_path,
            diff=diff,
            additions=additions,
            deletions=deletions,
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git diff error for {file_path}: {e}", exc_info=True)
        raise HTTPException(500, f"Git diff failed: {str(e)}")


@router.get("/branches", response_model=list[GitBranchResponse])
async def get_branches():
    """Get all branches with apex/ prefix highlighted.

    Returns:
        List of GitBranchResponse with branch details

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Get all branches with details
        rc, branches_out, stderr = await _run_git(
            "for-each-ref",
            "--format=%(refname:short)|%(objectname:short)|%(subject)|%(authorname)|%(committerdate:iso)",
            "refs/heads/",
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(500, f"Failed to get branches: {stderr}")

        # Get current branch
        rc, current_branch, _ = await _run_git(
            "rev-parse", "--abbrev-ref", "HEAD",
            cwd=workspace
        )
        current_branch = current_branch.strip()

        branches = []
        for line in branches_out.split("\n"):
            if not line.strip():
                continue

            parts = line.split("|")
            if len(parts) != 5:
                continue

            name, commit_hash, message, author, date = parts

            branches.append(GitBranchResponse(
                name=name,
                current=(name == current_branch),
                commit_hash=commit_hash,
                commit_message=message,
                commit_date=date,
                author=author,
                is_apex_branch=name.startswith("apex/"),
            ))

        # Sort: apex branches first, then current, then alphabetically
        branches.sort(
            key=lambda b: (
                not b.is_apex_branch,  # APEX branches first
                not b.current,          # Current branch next
                b.name                  # Then alphabetically
            )
        )

        return branches
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git branches error: {e}", exc_info=True)
        raise HTTPException(500, f"Git branches failed: {str(e)}")


@router.get("/commits", response_model=list[GitCommitResponse])
async def get_commits(limit: int = 50, branch: Optional[str] = None):
    """Get commit history for current or specified branch.

    Args:
        limit: Maximum number of commits to return (default 50)
        branch: Branch name (default: current branch)

    Returns:
        List of GitCommitResponse with commit details

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Determine branch
        if not branch:
            rc, branch_out, _ = await _run_git(
                "rev-parse", "--abbrev-ref", "HEAD",
                cwd=workspace
            )
            branch = branch_out.strip()

        # Get commit log with stats
        rc, log_out, stderr = await _run_git(
            "log",
            branch,
            f"-{limit}",
            "--pretty=format:%H|%h|%s|%an|%ai",
            "--shortstat",
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(500, f"Failed to get commits: {stderr}")

        commits = _parse_commit_log(log_out)

        return commits
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git commits error: {e}", exc_info=True)
        raise HTTPException(500, f"Git commits failed: {str(e)}")


@router.get("/branch-diff", response_model=list[GitFileChangeResponse])
async def get_branch_diff(branch: str, base_branch: str = "master"):
    """Get file changes in a branch compared to base branch.

    Args:
        branch: Branch to compare
        base_branch: Base branch to compare against (default: master)

    Returns:
        List of GitFileChangeResponse with file changes

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Check if base_branch exists, fallback to main if not
        rc, _, _ = await _run_git(
            "rev-parse", "--verify", base_branch,
            cwd=workspace
        )
        if rc != 0:
            # Try 'main' as fallback
            rc, _, _ = await _run_git(
                "rev-parse", "--verify", "main",
                cwd=workspace
            )
            if rc == 0:
                base_branch = "main"

        # Get numstat for branch diff
        rc, numstat, stderr = await _run_git(
            "diff", f"{base_branch}...{branch}", "--numstat",
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(500, f"Failed to get branch diff: {stderr}")

        changes = []
        for line in numstat.split("\n"):
            if not line.strip():
                continue

            parts = line.split("\t")
            if len(parts) != 3:
                continue

            additions_str, deletions_str, filepath = parts

            # Handle binary files
            if additions_str == "-" and deletions_str == "-":
                changes.append(GitFileChangeResponse(
                    path=filepath,
                    status="modified",
                    additions=0,
                    deletions=0,
                    binary=True,
                ))
                continue

            additions = int(additions_str) if additions_str != "-" else 0
            deletions = int(deletions_str) if deletions_str != "-" else 0

            # Determine status
            status = "modified"
            old_path = None

            if " => " in filepath:
                status = "renamed"
                parts = filepath.split(" => ")
                if len(parts) == 2:
                    old_path = parts[0].strip()
                    filepath = parts[1].strip()

            changes.append(GitFileChangeResponse(
                path=filepath,
                status=status,
                additions=additions,
                deletions=deletions,
                binary=False,
                old_path=old_path,
            ))

        return changes
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git branch diff error for {branch}: {e}", exc_info=True)
        raise HTTPException(500, f"Git branch diff failed: {str(e)}")


@router.delete("/branches/{branch_name}")
async def delete_branch(branch_name: str, force: bool = False):
    """Delete a git branch.

    Args:
        branch_name: Branch to delete
        force: Force delete even if not merged (default: False)

    Returns:
        Success message

    Raises:
        HTTPException: If git commands fail or branch is current branch
    """
    workspace = Path(config.workspace_root)

    try:
        # Get current branch to prevent deletion
        rc, current_branch, _ = await _run_git(
            "rev-parse", "--abbrev-ref", "HEAD",
            cwd=workspace
        )
        current_branch = current_branch.strip()

        if branch_name == current_branch:
            raise HTTPException(400, "Cannot delete the current branch")

        # Delete branch
        delete_flag = "-D" if force else "-d"
        rc, output, stderr = await _run_git(
            "branch", delete_flag, branch_name,
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(500, f"Failed to delete branch: {stderr}")

        return {"message": f"Branch '{branch_name}' deleted successfully", "output": output}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git branch delete error for {branch_name}: {e}", exc_info=True)
        raise HTTPException(500, f"Git branch delete failed: {str(e)}")


@router.post("/checkout")
async def checkout_branch(branch: str = Query(..., description="Branch name to checkout")):
    """Checkout (switch to) a git branch.

    Args:
        branch: Branch to checkout

    Returns:
        Success message

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Checkout branch
        rc, output, stderr = await _run_git(
            "checkout", branch,
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(400, f"Failed to checkout branch: {stderr}")

        return {"message": f"Switched to branch '{branch}'", "output": output}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git checkout error for {branch}: {e}", exc_info=True)
        raise HTTPException(500, f"Git checkout failed: {str(e)}")


@router.get("/stash/list", response_model=list[GitStashEntry])
async def list_stashes():
    """Get list of stashes.

    Returns:
        List of GitStashEntry with stash information

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Get stash list with format: index|name|message|branch|date
        rc, output, stderr = await _run_git(
            "stash", "list",
            "--pretty=format:%gd|%gs|%cr",
            cwd=workspace
        )
        if rc != 0 and "No stash entries found" not in stderr:
            raise HTTPException(500, f"Failed to list stashes: {stderr}")

        stashes = []
        for idx, line in enumerate(output.strip().split("\n") if output.strip() else []):
            if not line:
                continue
            parts = line.split("|", 2)
            if len(parts) >= 2:
                name = parts[0]  # e.g. "stash@{0}"
                message = parts[1] if len(parts) > 1 else ""
                date = parts[2] if len(parts) > 2 else ""

                # Extract branch from message (format: "WIP on branch: message" or "On branch: message")
                branch = "unknown"
                if ": " in message:
                    prefix = message.split(": ")[0]
                    if prefix.startswith("WIP on "):
                        branch = prefix.replace("WIP on ", "")
                    elif prefix.startswith("On "):
                        branch = prefix.replace("On ", "")

                stashes.append(GitStashEntry(
                    index=idx,
                    name=name,
                    message=message,
                    branch=branch,
                    date=date
                ))

        return stashes
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git stash list error: {e}", exc_info=True)
        raise HTTPException(500, f"Git stash list failed: {str(e)}")


@router.post("/stash/push")
async def create_stash(message: str = Query("WIP", description="Stash message")):
    """Create a new stash with current changes.

    Args:
        message: Optional stash message

    Returns:
        Success message

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Create stash
        rc, output, stderr = await _run_git(
            "stash", "push", "-m", message,
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(400, f"Failed to create stash: {stderr}")

        return {"message": f"Stash created: {message}", "output": output}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git stash push error: {e}", exc_info=True)
        raise HTTPException(500, f"Git stash push failed: {str(e)}")


@router.post("/stash/pop")
async def pop_stash(index: int = Query(0, description="Stash index to pop (0 is most recent)")):
    """Pop (apply and remove) a stash.

    Args:
        index: Stash index (0 is most recent)

    Returns:
        Success message

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Pop stash
        stash_ref = f"stash@{{{index}}}"
        rc, output, stderr = await _run_git(
            "stash", "pop", stash_ref,
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(400, f"Failed to pop stash: {stderr}")

        return {"message": f"Stash {stash_ref} popped successfully", "output": output}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git stash pop error: {e}", exc_info=True)
        raise HTTPException(500, f"Git stash pop failed: {str(e)}")


@router.post("/stash/apply")
async def apply_stash(index: int = Query(0, description="Stash index to apply")):
    """Apply a stash without removing it.

    Args:
        index: Stash index (0 is most recent)

    Returns:
        Success message

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Apply stash
        stash_ref = f"stash@{{{index}}}"
        rc, output, stderr = await _run_git(
            "stash", "apply", stash_ref,
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(400, f"Failed to apply stash: {stderr}")

        return {"message": f"Stash {stash_ref} applied successfully", "output": output}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git stash apply error: {e}", exc_info=True)
        raise HTTPException(500, f"Git stash apply failed: {str(e)}")


@router.delete("/stash/drop")
async def drop_stash(index: int = Query(0, description="Stash index to drop")):
    """Drop (delete) a stash.

    Args:
        index: Stash index (0 is most recent)

    Returns:
        Success message

    Raises:
        HTTPException: If git commands fail
    """
    workspace = Path(config.workspace_root)

    try:
        # Drop stash
        stash_ref = f"stash@{{{index}}}"
        rc, output, stderr = await _run_git(
            "stash", "drop", stash_ref,
            cwd=workspace
        )
        if rc != 0:
            raise HTTPException(400, f"Failed to drop stash: {stderr}")

        return {"message": f"Stash {stash_ref} dropped successfully", "output": output}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Git stash drop error: {e}", exc_info=True)
        raise HTTPException(500, f"Git stash drop failed: {str(e)}")
