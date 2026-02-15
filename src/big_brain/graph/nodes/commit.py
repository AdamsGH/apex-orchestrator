"""APEX Node: commit."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from pathlib import Path

from big_brain.config import config
from big_brain.graph.state import OrchestratorState, PhaseMetrics, TaskStatus
from big_brain.workers.git_isolation import cleanup_worktree, cleanup_all_worktrees

logger = logging.getLogger(__name__)


async def commit_node(state: OrchestratorState) -> dict:
    """Create git commit with all changes.

    Steps:
    1. Cleanup worktrees from previous execution
    2. Slugify task description for branch name
    3. Create or checkout branch apex/{slug}
    4. Stage all changed files
    5. Create commit with task description

    Args:
        state: Current orchestrator state with results

    Returns:
        Dict with status='done', messages with commit info, phase_metrics
    """
    start_time = time.time()
    messages: list[str] = ["Starting commit phase..."]
    
    # Cleanup all worktrees from subtasks
    workspace = config.workspace_root
    await cleanup_all_worktrees(workspace)
    
    # Collect all changed files
    changed_files: list[str] = []
    for result in state["results"].values():
        changed_files.extend(result["changed_files"])
    
    changed_files = list(set(changed_files))  # Deduplicate
    
    logger.info("Collected %d changed files from %d results", len(changed_files), len(state["results"]))
    if changed_files:
        logger.debug("Changed files: %s", changed_files[:10])
    
    # Fallback: detect changes directly from workspace if results are empty
    if not changed_files:
        logger.info("No changed_files in results, detecting changes from workspace...")
        messages.append("Detecting changes from workspace...")
        
        try:
            # Run git status --porcelain to detect changes
            result = await asyncio.create_subprocess_exec(
                "git",
                "status",
                "--porcelain",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=config.workspace_root,
            )
            stdout, stderr = await result.communicate()
            
            if result.returncode == 0:
                # Parse git status output: "XY filename"
                # X = index status, Y = working tree status
                # We want files that are modified (M), added (A), or untracked (??)
                status_output = stdout.decode().strip()
                if status_output:
                    for line in status_output.split("\n"):
                        if len(line) >= 3:
                            # Extract filename (skip first 3 chars: "XY ")
                            filename = line[3:].strip()
                            # Handle renamed files: "R  old -> new"
                            if " -> " in filename:
                                filename = filename.split(" -> ")[1]
                            changed_files.append(filename)
                    
                    changed_files = list(set(changed_files))  # Deduplicate
                    logger.info("Detected %d changed files from git status", len(changed_files))
                    messages.append(f"Detected {len(changed_files)} changed files from workspace")
                else:
                    logger.info("git status returned no changes")
            else:
                logger.warning("git status failed: %s", stderr.decode())
        except Exception as e:
            logger.warning("Failed to detect changes from workspace: %s", e)
    
    if not changed_files:
        messages.append("⚠️ No files to commit")
        logger.warning("No files to commit - no changes detected in workspace")
        duration = time.time() - start_time
        phase_metric: PhaseMetrics = {
            "tokens_used": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cost": 0.0,
            "duration": duration,
            "model": "",
            "call_count": 0,
        }
        return {
            "status": TaskStatus.DONE,
            "messages": messages,
            "phase_metrics": {"commit": phase_metric},
        }
    
    messages.append(f"Committing {len(changed_files)} files...")
    
    # Slugify task description for branch name
    slug = _slugify(state["task_description"])
    branch_name = f"apex/{slug}"
    
    messages.append(f"Branch: {branch_name}")
    
    try:
        # Check if branch exists
        result = await asyncio.create_subprocess_exec(
            "git",
            "rev-parse",
            "--verify",
            branch_name,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=config.workspace_root,
        )
        _, _ = await result.communicate()
        branch_exists = result.returncode == 0
        
        # Delete and recreate branch if it exists (to avoid stale state)
        if branch_exists:
            messages.append(f"Deleting stale branch {branch_name}...")
            result = await asyncio.create_subprocess_exec(
                "git",
                "branch",
                "-D",
                branch_name,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=config.workspace_root,
            )
            stdout, stderr = await result.communicate()
            if result.returncode != 0:
                logger.warning(f"Failed to delete branch {branch_name}: {stderr.decode()}")
            else:
                logger.info(f"Deleted stale branch {branch_name}")
        
        # Squash any interim retry commits
        proc = await asyncio.create_subprocess_exec(
            "git", "log", "--oneline", "-10",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            cwd=config.workspace_root,
        )
        stdout, _ = await proc.communicate()
        interim_count = stdout.decode().count("apex: interim commit for retry")
        if interim_count > 0:
            # Soft reset to before interim commits
            proc = await asyncio.create_subprocess_exec(
                "git", "reset", "--soft", f"HEAD~{interim_count}",
                cwd=config.workspace_root,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            await proc.communicate()
            logger.info("Squashed %d interim retry commits", interim_count)
        
        # Always create fresh branch from current HEAD
        messages.append(f"Creating fresh branch {branch_name}...")
        result = await asyncio.create_subprocess_exec(
            "git",
            "checkout",
            "-b",
            branch_name,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=config.workspace_root,
        )
        
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            error_msg = f"Failed to create branch: {stderr.decode()}"
            logger.error(error_msg)
            logger.debug(f"Git stdout: {stdout.decode()}")
            logger.debug(f"Git returncode: {result.returncode}")
            messages.append(f"❌ {error_msg}")
            return {
                "status": TaskStatus.FAILED,
                "messages": messages,
            }
        
        messages.append(f"✅ On branch {branch_name}")
        
        # Stage files
        messages.append(f"Staging {len(changed_files)} files...")
        logger.info("Staging %d files: %s", len(changed_files), changed_files[:5])
        result = await asyncio.create_subprocess_exec(
            "git",
            "add",
            *changed_files,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=config.workspace_root,
        )
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            error_msg = f"Failed to stage files: {stderr.decode()}"
            logger.error(error_msg)
            logger.debug(f"Git stdout: {stdout.decode()}")
            logger.debug(f"Git returncode: {result.returncode}")
            messages.append(f"❌ {error_msg}")
            return {
                "status": TaskStatus.FAILED,
                "messages": messages,
            }
        
        logger.info("✓ Files staged successfully")
        messages.append("✅ Files staged")
        
        # Verify git state before commit - check only staged changes
        logger.debug("Checking staged changes before commit...")
        result = await asyncio.create_subprocess_exec(
            "git", "diff", "--cached", "--name-only",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=config.workspace_root,
        )
        stdout, stderr = await result.communicate()
        staged_output = stdout.decode().strip()
        staged_files = staged_output.split('\n') if staged_output else []
        staged_files = [f for f in staged_files if f]  # Filter empty strings
        logger.debug(f"Staged files before commit: {staged_files}")

        if not staged_files:
            logger.warning("No staged changes found before commit")
            messages.append("⚠️ No staged changes for commit (files might already be committed)")
            duration = time.time() - start_time
            phase_metric: PhaseMetrics = {
                "tokens_used": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cost": 0.0,
                "duration": duration,
                "model": "",
                "call_count": 0,
            }
            return {
                "status": TaskStatus.FAILED,
                "messages": messages,
                "phase_metrics": {"commit": phase_metric},
            }
        
        # Create commit
        commit_message = f"feat(apex): {state['task_description']}"

        # Validate encoding
        try:
            commit_message.encode('utf-8')
        except UnicodeEncodeError as e:
            logger.error(f"Commit message encoding error: {e}")
            messages.append(f"❌ Commit message contains invalid characters")
            duration = time.time() - start_time
            phase_metric: PhaseMetrics = {
                "tokens_used": 0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cost": 0.0,
                "duration": duration,
                "model": "",
                "call_count": 0,
            }
            return {
                "status": TaskStatus.FAILED,
                "messages": messages,
                "phase_metrics": {"commit": phase_metric},
            }

        # Limit length (git branch names have limits)
        if len(commit_message) > 200:
            logger.warning(f"Commit message truncated from {len(commit_message)} to 200 chars")
            commit_message = commit_message[:200]

        messages.append(f"Creating commit: {commit_message}")
        logger.info("Creating commit with message: %s", commit_message)

        result = await asyncio.create_subprocess_exec(
            "git",
            "commit",
            "-m",
            commit_message,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=config.workspace_root,
        )
        stdout, stderr = await result.communicate()
        if result.returncode != 0:
            stdout_text = stdout.decode()
            stderr_text = stderr.decode()
            combined = (stdout_text + stderr_text).lower()
            if "nothing to commit" in combined:
                messages.append("✅ Changes already committed (via merge)")
                logger.info("No new changes to commit (already committed)")
                # Fall through to success
            else:
                error_msg = f"Failed to commit: {stderr_text or stdout_text}"
                logger.error(error_msg)
                logger.debug(f"Git stdout: {stdout_text}")
                logger.debug(f"Git returncode: {result.returncode}")
                messages.append(f"❌ {error_msg}")
                return {
                    "status": TaskStatus.FAILED,
                    "messages": messages,
                }
        
        commit_output = stdout.decode().strip()
        logger.info("✓ Commit created: %s", commit_output)
        messages.append(f"✅ Committed: {commit_output}")
        messages.append(f"✅ All changes committed to branch {branch_name}")

        duration = time.time() - start_time
        phase_metric: PhaseMetrics = {
            "tokens_used": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cost": 0.0,
            "duration": duration,
            "model": "",
            "call_count": 0,
        }

        return {
            "status": TaskStatus.DONE,
            "messages": messages,
            "phase_metrics": {"commit": phase_metric},
        }
    
    except Exception as e:
        error_msg = f"Commit failed: {str(e)}"
        logger.error(error_msg, exc_info=True)  # Add exc_info=True to capture traceback
        logger.debug(f"Exception type: {type(e).__name__}, repr: {repr(e)}")
        messages.append(f"❌ {error_msg}")
        
        # Add missing phase_metrics to match other nodes
        duration = time.time() - start_time
        phase_metric: PhaseMetrics = {
            "tokens_used": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cost": 0.0,
            "duration": duration,
            "model": "",
            "call_count": 0,
        }
        
        return {
            "status": TaskStatus.FAILED,
            "messages": messages,
            "phase_metrics": {"commit": phase_metric},
        }


def _slugify(text: str) -> str:
    """Convert text to slug format for branch name.
    
    Args:
        text: Text to slugify
        
    Returns:
        Slugified text (lowercase, dashes, alphanumeric only)
        
    Example:
        >>> _slugify("Добавь поле description к модели Tag")
        'add-field-description-to-tag-model'
    """
    # Convert to lowercase
    slug = text.lower()
    
    # Replace non-alphanumeric characters with dashes
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    
    # Remove leading/trailing dashes
    slug = slug.strip("-")
    
    # Limit length to 50 chars for git branch name
    slug = slug[:50]
    
    return slug
