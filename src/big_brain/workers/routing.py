"""APEX RouteLLM integration — automatic strong/weak model selection."""

from __future__ import annotations

import logging

from big_brain.config import config
from big_brain.graph.state import SubTask

logger = logging.getLogger(__name__)

# Short name → full model ID mapping
MODEL_MAPPING: dict[str, str] = {
    "sonnet": config.models.orchestrator,
    "haiku": config.models.worker_default,
    "cheap": config.models.worker_cheap,
    "large": config.models.worker_large_ctx,
}


def get_orchestrator_model() -> str:
    """Return the orchestrator model (always strong)."""
    return config.models.orchestrator


def litellm_model(model: str) -> str:
    """Add ``openrouter/`` prefix for LiteLLM calls.

    LiteLLM uses the prefix to pick the right provider.  Without it,
    ``anthropic/claude-*`` is interpreted as direct Anthropic API,
    causing a double ``/v1/v1/`` in the URL when ``api_base`` points
    to OpenRouter.
    """
    if model.startswith("openrouter/"):
        return model
    return f"openrouter/{model}"


def get_model_for_subtask(subtask: SubTask) -> str:
    """Select model for a subtask.

    Priority:
    1. If subtask has an explicit model set → use MODEL_MAPPING
    2. Else → use RouteLLM threshold-based routing

    Args:
        subtask: SubTask definition with optional ``model`` field.

    Returns:
        Full model identifier string (e.g. ``anthropic/claude-sonnet-4-20250514``).
    """
    model_short = subtask.get("model", "")

    # Explicit model override
    if model_short and model_short in MODEL_MAPPING:
        model = MODEL_MAPPING[model_short]
        logger.debug("Subtask %s: explicit model %s → %s", subtask["id"], model_short, model)
        return model

    # RouteLLM-based routing: use description complexity as heuristic
    description = subtask.get("description", "")
    score = _complexity_score(description, subtask.get("files", []))

    if score >= config.routellm.threshold:
        model = config.routellm.strong_model
        logger.info("Subtask %s: routed to STRONG (%s), score=%.2f", subtask["id"], model, score)
    else:
        model = config.routellm.weak_model
        logger.info("Subtask %s: routed to WEAK (%s), score=%.2f", subtask["id"], model, score)

    return model


def _complexity_score(description: str, files: list[str]) -> float:
    """Heuristic complexity score for routing decisions.

    Simple heuristic based on:
    - Description length (longer = more complex)
    - Number of files affected
    - Presence of complexity keywords

    Returns:
        Float in [0, 1] range.
    """
    score = 0.0

    # Description length factor (0.0-0.3)
    desc_len = len(description)
    if desc_len > 200:
        score += 0.3
    elif desc_len > 100:
        score += 0.2
    else:
        score += 0.1

    # File count factor (0.0-0.3)
    file_count = len(files)
    if file_count > 5:
        score += 0.3
    elif file_count > 2:
        score += 0.2
    elif file_count > 0:
        score += 0.1

    # Keyword complexity factor (0.0-0.4)
    complexity_keywords = [
        "refactor", "migrate", "architecture", "security",
        "authentication", "authorization", "database", "migration",
        "performance", "optimization", "concurrent", "async",
        "test", "integration",
    ]
    desc_lower = description.lower()
    keyword_hits = sum(1 for kw in complexity_keywords if kw in desc_lower)
    score += min(keyword_hits * 0.1, 0.4)

    return min(score, 1.0)
