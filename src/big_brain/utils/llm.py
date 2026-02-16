"""Shared LLM factory — creates ChatLiteLLM instances for multi-provider routing."""

from __future__ import annotations

import logging
import os
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from langchain_litellm import ChatLiteLLM

from big_brain.config import config

logger = logging.getLogger(__name__)


# ============================================================================
# Token Usage Tracking Callback
# ============================================================================


class UsageTrackingCallback(BaseCallbackHandler):
    """Track token usage across multiple LLM calls via LangChain callbacks.

    Works with any provider routed through LiteLLM.
    This callback captures usage from LLMResult.llm_output which ChatLiteLLM populates
    from the raw API response.
    """

    def __init__(self) -> None:
        super().__init__()
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._total_tokens = 0
        self._call_count = 0

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        """Called when LLM call completes. Extract usage from response."""
        self._call_count += 1

        # Try llm_output.token_usage (standard path)
        if response.llm_output:
            usage = response.llm_output.get("token_usage", {})
            if usage and usage.get("total_tokens", 0) > 0:
                self._prompt_tokens += usage.get("prompt_tokens", 0)
                self._completion_tokens += usage.get("completion_tokens", 0)
                self._total_tokens += usage.get("total_tokens", 0)
                logger.debug(
                    "UsageCallback: captured tokens from llm_output.token_usage: %s",
                    usage,
                )
                return

            # Try llm_output.usage (alternative path)
            usage = response.llm_output.get("usage", {})
            if usage and usage.get("total_tokens", 0) > 0:
                self._prompt_tokens += usage.get("prompt_tokens", 0)
                self._completion_tokens += usage.get("completion_tokens", 0)
                self._total_tokens += usage.get("total_tokens", 0)
                logger.debug(
                    "UsageCallback: captured tokens from llm_output.usage: %s",
                    usage,
                )
                return

        # Try generation_info on individual generations
        for gen_list in response.generations:
            for gen in gen_list:
                info = getattr(gen, "generation_info", None) or {}
                usage = info.get("usage", {}) or info.get("token_usage", {})
                if usage and usage.get("total_tokens", 0) > 0:
                    self._prompt_tokens += usage.get("prompt_tokens", 0)
                    self._completion_tokens += usage.get("completion_tokens", 0)
                    self._total_tokens += usage.get("total_tokens", 0)
                    logger.debug(
                        "UsageCallback: captured tokens from generation_info: %s",
                        usage,
                    )
                    return

                # Also check message.usage_metadata (LangChain AIMessage path)
                message = getattr(gen, "message", None)
                if message:
                    usage_meta = getattr(message, "usage_metadata", None)
                    if usage_meta:
                        input_tokens = getattr(usage_meta, "input_tokens", 0) or 0
                        output_tokens = getattr(usage_meta, "output_tokens", 0) or 0
                        if input_tokens > 0 or output_tokens > 0:
                            self._prompt_tokens += input_tokens
                            self._completion_tokens += output_tokens
                            self._total_tokens += input_tokens + output_tokens
                            logger.debug(
                                "UsageCallback: captured tokens from message.usage_metadata: "
                                "input=%d, output=%d",
                                input_tokens,
                                output_tokens,
                            )
                            return

        # Log diagnostic info when no usage captured
        logger.warning(
            "UsageCallback call #%d: no usage data found. "
            "llm_output keys=%s, generations=%d",
            self._call_count,
            list((response.llm_output or {}).keys()),
            sum(len(gl) for gl in response.generations),
        )

    def get_metrics(self) -> dict[str, Any]:
        return {
            "prompt_tokens": self._prompt_tokens,
            "completion_tokens": self._completion_tokens,
            "total_tokens": self._total_tokens,
            "call_count": self._call_count,
        }


def _get_langfuse_callbacks() -> list[BaseCallbackHandler]:
    """Get Langfuse LangChain callback if configured. Returns empty list if not."""
    if not os.getenv("LANGFUSE_PUBLIC_KEY"):
        return []
    try:
        from langfuse.callback import CallbackHandler as LangfuseCallbackHandler
        return [LangfuseCallbackHandler()]
    except ImportError:
        logger.debug("langfuse not installed, skipping Langfuse callback")
        return []


def create_llm(
    model: str,
    temperature: float = 0,
    max_tokens: int | None = None,
    timeout: int | None = None,
) -> ChatLiteLLM:
    """Create a ChatLiteLLM instance with multi-provider routing.

    LiteLLM routes by model prefix:
      - "openrouter/anthropic/claude-sonnet-4.5" → OpenRouter
      - "anthropic/claude-sonnet-4.5" → Anthropic direct
      - "openai/gpt-4o" → OpenAI direct

    API keys are read from env vars automatically by LiteLLM:
      - OPENROUTER_API_KEY, ANTHROPIC_API_KEY, OPENAI_API_KEY, etc.

    Args:
        model: Full model ID with provider prefix
        temperature: Sampling temperature
        max_tokens: Max output tokens (None = model default)
        timeout: Request timeout in seconds

    Returns:
        Configured ChatLiteLLM instance
    """
    kwargs: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if timeout is not None:
        kwargs["timeout"] = timeout
    return ChatLiteLLM(**kwargs)


def get_model_pricing(model_id: str) -> dict[str, float]:
    """Get model pricing (per 1M tokens).

    Args:
        model_id: Model identifier (with provider prefix)

    Returns:
        Dict with "input" and "output" prices per 1M tokens
    """
    pricing_map: dict[str, dict[str, float]] = {
        # Anthropic via OpenRouter
        "openrouter/anthropic/claude-opus-4-6": {"input": 15.0, "output": 75.0},
        "openrouter/anthropic/claude-sonnet-4.5": {"input": 3.0, "output": 15.0},
        "openrouter/anthropic/claude-sonnet-4-20250514": {"input": 3.0, "output": 15.0},
        "openrouter/anthropic/claude-haiku-4.5": {"input": 0.8, "output": 4.0},
        "openrouter/anthropic/claude-3-5-haiku-20241022": {"input": 0.8, "output": 4.0},
        # Google via OpenRouter
        "openrouter/google/gemini-3-flash-preview": {"input": 0.15, "output": 0.6},
        "openrouter/google/gemini-2.5-pro-preview-06-05": {"input": 1.25, "output": 10.0},
        # DeepSeek via OpenRouter
        "openrouter/deepseek/deepseek-chat": {"input": 0.14, "output": 0.28},
        # Direct provider format
        "anthropic/claude-sonnet-4.5": {"input": 3.0, "output": 15.0},
        "anthropic/claude-haiku-4.5": {"input": 0.8, "output": 4.0},
        "google/gemini-3-flash-preview": {"input": 0.15, "output": 0.6},
    }
    default = {"input": 3.0, "output": 15.0}
    return pricing_map.get(model_id, default)
