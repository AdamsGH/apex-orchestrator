"""Cost tracking utility using LiteLLM callbacks and thread-safe global storage.

This module provides:
1. Thread-safe metric collection using global dict with Lock
2. LiteLLM callback registration for automatic tracking
3. Context manager for scoped metric collection

Usage:
    with track_llm_cost() as tracker:
        # Make LLM calls here (even in thread pool via run_in_executor)
        response = await litellm.acompletion(...)

    metrics = tracker.get_metrics()
    print(f"Tokens: {metrics['total_tokens']}, Cost: ${metrics['total_cost']}")
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any

import litellm

logger = logging.getLogger(__name__)

# Global registry of active trackers (thread-safe)
_active_trackers: dict[str, "CostTracker"] = {}
_trackers_lock = threading.Lock()

# Thread-local storage to track which tracker ID is active in current thread
_thread_local = threading.local()


@dataclass
class LLMMetrics:
    """Aggregated LLM usage metrics."""

    total_tokens: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_cost: float = 0.0
    call_count: int = 0
    model_calls: dict[str, int] = field(default_factory=dict)


class CostTracker:
    """Thread-safe LLM cost tracker using global registry.

    This tracker works across thread boundaries (e.g., with run_in_executor)
    by storing itself in a global dict and setting the tracker ID in thread-local storage.
    """

    def __init__(self) -> None:
        self.metrics = LLMMetrics()
        self.tracker_id = str(uuid.uuid4())

    def record_call(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        total_cost: float,
    ) -> None:
        """Record a single LLM call (thread-safe).

        Args:
            model: Model name/identifier
            prompt_tokens: Input tokens used
            completion_tokens: Output tokens generated
            total_cost: Cost in USD for this call
        """
        self.metrics.total_tokens += prompt_tokens + completion_tokens
        self.metrics.prompt_tokens += prompt_tokens
        self.metrics.completion_tokens += completion_tokens
        self.metrics.total_cost += total_cost
        self.metrics.call_count += 1

        # Track model usage
        if model not in self.metrics.model_calls:
            self.metrics.model_calls[model] = 0
        self.metrics.model_calls[model] += 1

        logger.debug(
            "LLM call recorded: model=%s, tokens=%d+%d=%d, cost=$%.4f",
            model,
            prompt_tokens,
            completion_tokens,
            prompt_tokens + completion_tokens,
            total_cost,
        )

    def get_metrics(self) -> dict[str, Any]:
        """Get current metrics as dict.

        Returns:
            Dict with total_tokens, prompt_tokens, completion_tokens, total_cost, call_count, model_calls
        """
        return {
            "total_tokens": self.metrics.total_tokens,
            "prompt_tokens": self.metrics.prompt_tokens,
            "completion_tokens": self.metrics.completion_tokens,
            "total_cost": self.metrics.total_cost,
            "call_count": self.metrics.call_count,
            "model_calls": dict(self.metrics.model_calls),
        }

    def __enter__(self) -> CostTracker:
        """Enter context manager: register tracker globally and in current thread."""
        with _trackers_lock:
            _active_trackers[self.tracker_id] = self
        _thread_local.tracker_id = self.tracker_id
        logger.debug(f"CostTracker {self.tracker_id[:8]} activated")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Exit context manager: unregister tracker."""
        _thread_local.tracker_id = None
        with _trackers_lock:
            _active_trackers.pop(self.tracker_id, None)
        logger.debug(f"CostTracker {self.tracker_id[:8]} deactivated")


def track_llm_cost() -> CostTracker:
    """Create a context manager for tracking LLM costs.

    Returns:
        CostTracker context manager

    Example:
        with track_llm_cost() as tracker:
            response = await litellm.acompletion(...)

        metrics = tracker.get_metrics()
        print(f"Cost: ${metrics['total_cost']}")
    """
    return CostTracker()


def litellm_success_callback(
    kwargs: dict[str, Any],
    completion_response: Any,
    start_time: float,
    end_time: float,
) -> None:
    """LiteLLM success callback to record metrics.

    This callback is called after every successful LLM completion.
    Finds the active CostTracker and records metrics.

    Strategy:
    1. Try to get tracker_id from current thread's thread-local storage
    2. If not found (e.g., in executor thread), use the only active tracker if there's exactly one
    3. If multiple trackers are active, cannot determine which one to use (edge case)

    Args:
        kwargs: Original completion arguments
        completion_response: LiteLLM response object
        start_time: Request start timestamp
        end_time: Request end timestamp
    """
    # Try to get tracker_id from metadata first (most reliable)
    metadata = kwargs.get("metadata", {})
    tracker_id = metadata.get("tracker_id") if isinstance(metadata, dict) else None

    logger.debug(f"[CALLBACK] metadata tracker_id: {tracker_id[:8] if tracker_id else None}")

    # Fallback to thread-local if metadata not provided
    if tracker_id is None:
        tracker_id = getattr(_thread_local, "tracker_id", None)
        logger.debug(f"[CALLBACK] thread-local tracker_id: {tracker_id[:8] if tracker_id else None}")

    tracker = None
    if tracker_id is not None:
        # Direct lookup by ID (from metadata or thread-local)
        with _trackers_lock:
            tracker = _active_trackers.get(tracker_id)
            logger.debug(f"[CALLBACK] Found tracker by ID: {tracker is not None}, active count: {len(_active_trackers)}")
    else:
        # Fallback: if exactly one tracker is active, use it
        # This handles cases where neither metadata nor thread-local worked
        with _trackers_lock:
            active_count = len(_active_trackers)
            logger.debug(f"[CALLBACK] No tracker_id, active trackers: {active_count}")
            if active_count == 1:
                tracker = next(iter(_active_trackers.values()))
                logger.info("Using fallback: single active tracker")
            elif active_count > 1:
                logger.warning(
                    "Multiple trackers active (%d), cannot determine which to use",
                    active_count
                )

    if tracker is None:
        # No active tracker - this is normal for calls outside tracking context
        logger.debug("[CALLBACK] No tracker found, skipping metric recording")
        return

    try:
        # Extract model from response or kwargs
        model = getattr(completion_response, "model", None) or kwargs.get("model", "unknown")

        # Extract token usage
        usage = getattr(completion_response, "usage", None)
        if usage is None:
            logger.debug("No usage data in completion response")
            return

        prompt_tokens = getattr(usage, "prompt_tokens", 0)
        completion_tokens = getattr(usage, "completion_tokens", 0)

        # Try to get cost from response metadata
        # LiteLLM adds _hidden_params with cost info
        total_cost = 0.0
        if hasattr(completion_response, "_hidden_params"):
            hidden = completion_response._hidden_params
            if isinstance(hidden, dict):
                total_cost = hidden.get("response_cost", 0.0)

        # If no cost in response, calculate using litellm.completion_cost
        if total_cost == 0.0:
            try:
                total_cost = litellm.completion_cost(completion_response=completion_response)
            except Exception as e:
                logger.debug("Failed to calculate cost: %s", e)

        tracker.record_call(
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_cost=total_cost,
        )

    except Exception as e:
        logger.warning("Failed to record LLM metrics: %s", e, exc_info=True)


def register_litellm_callback() -> None:
    """Register the success callback with LiteLLM.

    This should be called once at application startup.
    After registration, all LiteLLM calls will trigger the callback.
    """
    # Register success callback (as a list)
    litellm.success_callback = [litellm_success_callback]

    # Use print() to ensure visibility regardless of log level
    print(f"[COST_TRACKING] Callback registered: {litellm.success_callback}")
    logger.info(
        "LiteLLM cost tracking callback registered: %s",
        litellm.success_callback
    )
