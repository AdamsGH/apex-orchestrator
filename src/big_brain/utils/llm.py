"""Shared LLM factory — creates ChatOpenAI instances configured for Bifrost/OpenRouter."""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from langchain_openai import ChatOpenAI

from big_brain.config import config

logger = logging.getLogger(__name__)


# ============================================================================
# Token Usage Tracking Callback
# ============================================================================


class UsageTrackingCallback(BaseCallbackHandler):
    """Track token usage across multiple LLM calls via LangChain callbacks.

    Works with OpenRouter/Bifrost where response_metadata may not contain usage.
    This callback captures usage from LLMResult.llm_output which ChatOpenAI populates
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

        # Try llm_output.token_usage (ChatOpenAI standard path)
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


def create_llm(
    model: str,
    temperature: float = 0,
    max_tokens: int | None = None,
    timeout: int | None = None,
) -> ChatOpenAI:
    """Create a ChatOpenAI instance configured for Bifrost/OpenRouter.

    Args:
        model: Full model ID (e.g., "openrouter/anthropic/claude-sonnet-4.5")
        temperature: Sampling temperature
        max_tokens: Max output tokens (None = model default)
        timeout: Request timeout in seconds

    Returns:
        Configured ChatOpenAI instance
    """
    kwargs: dict = {
        "model": model,
        "api_key": config.models.api_key,
        "base_url": config.models.base_url,
        "temperature": temperature,
        # Include usage metadata in streaming responses
        "stream_usage": True,
        # Extra headers for OpenRouter to include usage
        "default_headers": {
            "HTTP-Referer": "https://apex.local",
            "X-Title": "APEX Orchestrator",
        },
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    if timeout is not None:
        kwargs["timeout"] = timeout
    return ChatOpenAI(**kwargs)


def get_model_pricing(model_id: str) -> dict[str, float]:
    """Get model pricing (per 1M tokens).

    Args:
        model_id: OpenRouter model identifier

    Returns:
        Dict with "input" and "output" prices per 1M tokens
    """
    # Pricing per 1M tokens — keys match Bifrost/OpenRouter model IDs
    pricing_map: dict[str, dict[str, float]] = {
        # Anthropic via Bifrost (openrouter/provider/model format)
        "openrouter/anthropic/claude-opus-4-6": {"input": 15.0, "output": 75.0},
        "openrouter/anthropic/claude-sonnet-4.5": {"input": 3.0, "output": 15.0},
        "openrouter/anthropic/claude-sonnet-4-20250514": {"input": 3.0, "output": 15.0},
        "openrouter/anthropic/claude-haiku-4.5": {"input": 0.8, "output": 4.0},
        "openrouter/anthropic/claude-3-5-haiku-20241022": {"input": 0.8, "output": 4.0},
        # Google via Bifrost
        "openrouter/google/gemini-3-flash-preview": {"input": 0.15, "output": 0.6},
        "openrouter/google/gemini-2.5-pro-preview-06-05": {"input": 1.25, "output": 10.0},
        # DeepSeek via Bifrost
        "openrouter/deepseek/deepseek-chat": {"input": 0.14, "output": 0.28},
        # Direct OpenRouter format (without openrouter/ prefix) — fallback
        "anthropic/claude-sonnet-4.5": {"input": 3.0, "output": 15.0},
        "anthropic/claude-haiku-4.5": {"input": 0.8, "output": 4.0},
        "google/gemini-3-flash-preview": {"input": 0.15, "output": 0.6},
    }
    default = {"input": 3.0, "output": 15.0}
    return pricing_map.get(model_id, default)
