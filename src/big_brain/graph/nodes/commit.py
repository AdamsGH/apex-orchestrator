"""APEX Node: commit."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from pathlib import Path

from big_brain.config import config
from big_brain.graph.state import OrchestratorState, PhaseMetrics, TaskStatus

logger = logging.getLogger(__name__)


async def commit_node(state: OrchestratorState) -> dict:
    """Create git commit with all changes.

    Steps:
    1. Slugify task description for branch name
    2. Create or checkout branch apex/{slug}
    3. Stage all changed files
    4. Create commit with task description

    Args:
        state: Current orchestrator state with results

    Returns:
        Dict with status='done', messages with commit info, phase_metrics
    """
    start_time = time.time()
    messages: list[str] = ["Starting commit phase..."]
    
    # Collect all changed files
    changed_files: list[str] = []
    for result in state["results"].values():
        changed_files.extend(result["changed_files"])
    
    changed_files = list(set(changed_files))  # Deduplicate
    
    if not changed_files:
        messages.append("⚠️ No files to commit")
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
        
        # Create or checkout branch
        if branch_exists:
            messages.append(f"Checking out existing branch {branch_name}...")
            result = await asyncio.create_subprocess_exec(
                "git",
                "checkout",
                branch_name,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=config.workspace_root,
            )
        else:
            messages.append(f"Creating new branch {branch_name}...")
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
            error_msg = f"Failed to checkout branch: {stderr.decode()}"
            logger.error(error_msg)
            messages.append(f"❌ {error_msg}")
            return {
                "status": TaskStatus.FAILED,
                "messages": messages,
            }
        
        messages.append(f"✅ On branch {branch_name}")
        
        # Stage files
        messages.append(f"Staging {len(changed_files)} files...")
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
            messages.append(f"❌ {error_msg}")
            return {
                "status": TaskStatus.FAILED,
                "messages": messages,
            }
        
        messages.append("✅ Files staged")
        
        # Create commit
        commit_message = f"feat(apex): {state['task_description']}"
        messages.append(f"Creating commit: {commit_message}")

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
            error_msg = f"Failed to commit: {stderr.decode()}"
            logger.error(error_msg)
            messages.append(f"❌ {error_msg}")
            return {
                "status": TaskStatus.FAILED,
                "messages": messages,
            }
        
        commit_output = stdout.decode().strip()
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
        logger.error(error_msg)
        messages.append(f"❌ {error_msg}")
        return {
            "status": TaskStatus.FAILED,
            "messages": messages,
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
