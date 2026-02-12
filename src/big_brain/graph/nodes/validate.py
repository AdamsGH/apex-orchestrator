"""APEX Node: validate."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Any

import litellm

from big_brain.config import config
from big_brain.graph.state import OrchestratorState, TaskStatus
from big_brain.workers.routing import get_orchestrator_model, litellm_model

logger = logging.getLogger(__name__)


async def validate_node(state: OrchestratorState) -> dict:
    """Validate all worker results and check for conflicts.
    
    Performs 4 checks:
    1. All workers succeeded (success=True)
    2. Changed files exist and are readable
    3. LLM code review via Sonnet
    4. Python syntax check for .py files
    
    Args:
        state: Current orchestrator state with results from workers
        
    Returns:
        Dict with validation_errors, retry_count, status, and messages
    """
    validation_errors: list[str] = []
    messages: list[str] = [f"Validating {len(state['results'])} worker results..."]
    
    # Check 1: All workers succeeded
    for subtask_id, result in state["results"].items():
        if not result["success"]:
            error_msg = f"Subtask {subtask_id} failed: {result['error']}"
            validation_errors.append(error_msg)
            messages.append(f"❌ {error_msg}")
    
    if validation_errors:
        logger.warning(f"Worker failures detected: {validation_errors}")
        return {
            "validation_errors": validation_errors,
            "retry_count": 1,
            "status": TaskStatus.FAILED,
            "messages": messages,
        }
    
    messages.append("✅ All workers succeeded")
    
    # Collect all changed files
    changed_files: list[str] = []
    for result in state["results"].values():
        changed_files.extend(result["changed_files"])
    
    changed_files = list(set(changed_files))  # Deduplicate
    messages.append(f"Changed files: {changed_files}")
    
    # Check 2: Files exist and read content
    file_contents: dict[str, str] = {}
    for file_path in changed_files:
        try:
            full_path = Path(file_path)
            if not full_path.exists():
                error_msg = f"File not found: {file_path}"
                validation_errors.append(error_msg)
                messages.append(f"❌ {error_msg}")
                continue
            
            content = full_path.read_text(encoding="utf-8")
            file_contents[file_path] = content
        except Exception as e:
            error_msg = f"Failed to read {file_path}: {str(e)}"
            validation_errors.append(error_msg)
            messages.append(f"❌ {error_msg}")
    
    if validation_errors:
        logger.warning(f"File read errors: {validation_errors}")
        return {
            "validation_errors": validation_errors,
            "retry_count": 1,
            "status": TaskStatus.FAILED,
            "messages": messages,
        }
    
    messages.append("✅ All files readable")
    
    # Check 3: Python syntax check for .py files
    py_files = [f for f in changed_files if f.endswith(".py")]
    for py_file in py_files:
        try:
            result = await asyncio.create_subprocess_exec(
                "python",
                "-m",
                "py_compile",
                py_file,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await result.communicate()
            
            if result.returncode != 0:
                error_msg = f"Syntax error in {py_file}: {stderr.decode()}"
                validation_errors.append(error_msg)
                messages.append(f"❌ {error_msg}")
        except Exception as e:
            logger.warning(f"Failed to check syntax for {py_file}: {e}")
    
    if validation_errors:
        logger.warning(f"Syntax errors detected: {validation_errors}")
        return {
            "validation_errors": validation_errors,
            "retry_count": 1,
            "status": TaskStatus.FAILED,
            "messages": messages,
        }
    
    messages.append("✅ Python syntax valid")
    
    # Check 4: LLM code review
    try:
        review_result = await _llm_code_review(
            task_description=state["task_description"],
            file_contents=file_contents,
        )
        
        if not review_result["approved"]:
            validation_errors.extend(review_result["errors"])
            for error in review_result["errors"]:
                messages.append(f"❌ {error}")
            for suggestion in review_result["suggestions"]:
                messages.append(f"💡 {suggestion}")
        else:
            messages.append("✅ LLM code review passed")
            for suggestion in review_result["suggestions"]:
                messages.append(f"💡 {suggestion}")
    
    except Exception as e:
        logger.error(f"LLM code review failed: {e}")
        error_msg = f"Code review error: {str(e)}"
        validation_errors.append(error_msg)
        messages.append(f"❌ {error_msg}")
    
    # Determine next step
    if validation_errors:
        # retry_count uses operator.add; if accumulated + 1 >= max, route will go to "fail"
        will_fail = (state.get("retry_count", 0) + 1) >= config.worker.max_retries
        return {
            "validation_errors": validation_errors,
            "retry_count": 1,
            "status": TaskStatus.FAILED if will_fail else TaskStatus.EXECUTING,
            "messages": messages,
        }
    
    messages.append("✅ All validations passed")
    return {
        "validation_errors": [],
        "retry_count": 0,
        "status": TaskStatus.COMMITTING,
        "messages": messages,
    }


async def _llm_code_review(
    task_description: str,
    file_contents: dict[str, str],
) -> dict[str, Any]:
    """Call LLM via LiteLLM for code review.

    Args:
        task_description: Original task description
        file_contents: Mapping of file paths to their content

    Returns:
        Dict with approved (bool), errors (list), suggestions (list)
    """
    if not config.models.api_key:
        raise ValueError("OPENROUTER_API_KEY not set")

    # Load validate prompt
    prompt_path = config.prompts_dir / "validate.md"
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt not found: {prompt_path}")

    prompt_template = prompt_path.read_text(encoding="utf-8")

    # Format changes for the prompt
    changes_text = "\n\n".join(
        f"## {path}\n```\n{content}\n```"
        for path, content in file_contents.items()
    )

    prompt = prompt_template.format(
        task_description=task_description,
        changes=changes_text,
    )

    model = litellm_model(get_orchestrator_model())

    response = await litellm.acompletion(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        api_key=config.models.api_key,
        api_base=config.models.base_url,
        temperature=0.3,
        max_tokens=1000,
        timeout=60,
        response_format={"type": "json_object"},
        drop_params=config.litellm.drop_params,
    )

    content = response.choices[0].message.content

    # Parse JSON response
    try:
        # Try to extract JSON from markdown code block (fallback for models
        # that wrap JSON in ```json ... ```)
        json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
        if json_match:
            json_str = json_match.group(1)
        else:
            json_str = content

        review = json.loads(json_str)
        return {
            "approved": review.get("approved", False),
            "errors": review.get("errors", []),
            "suggestions": review.get("suggestions", []),
        }
    except json.JSONDecodeError as e:
        logger.error("Failed to parse LLM response: %s", content)
        raise ValueError(f"Invalid JSON in LLM response: {e}")


def should_retry(state: OrchestratorState) -> str:
    """Determine next step based on validation results.
    
    Args:
        state: Current orchestrator state
        
    Returns:
        'commit' if no errors, 'fail' if max retries exceeded, 'retry' otherwise
    """
    if len(state["validation_errors"]) == 0:
        return "commit"
    
    if state["retry_count"] >= config.worker.max_retries:
        return "fail"
    
    return "retry"
