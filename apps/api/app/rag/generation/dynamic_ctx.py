"""
CiteLatch — grounded answer generation: dynamic context sizing.

Calculates optimal num_ctx based on token counts for context, system prompt,
query, and max output tokens, clamped to provider-specific limits.
"""

from __future__ import annotations

import threading
from typing import Any

import tiktoken

from app.config import get_model_config, normalize_provider
from app.llm.local_llm import LOCAL_LLM_PROVIDERS
from app.observability.logging import get_logger

logger = get_logger(__name__)

__all__ = ["calculate_dynamic_num_ctx", "encode_tokens"]

_ENCODER_LOCK = threading.Lock()
_ENCODER_CACHE: dict[str, Any] = {}
_TIKTOKEN_OFFLINE = False


def _get_tiktoken_encoder(model_name: str | None = None) -> Any | None:
    """Return a cached tiktoken encoder, or None when offline/uncached.

    tiktoken downloads BPE ranks from openaipublic.blob.core.windows.net on
    first use when not pre-cached; in Local Offline Mode / airgapped hosts
    that lookup fails and must fall back to deterministic estimation instead
    of crashing generation into ABSTAIN.
    """
    global _TIKTOKEN_OFFLINE
    if _TIKTOKEN_OFFLINE:
        return None

    cache_key = "cl100k_base"
    if model_name:
        try:
            cache_key = tiktoken.encoding_name_for_model(model_name)
        except KeyError:
            cache_key = "cl100k_base"

    with _ENCODER_LOCK:
        if _TIKTOKEN_OFFLINE:
            return None
        cached = _ENCODER_CACHE.get(cache_key)
        if cached is not None:
            return cached
        try:
            enc = tiktoken.get_encoding(cache_key)
            _ENCODER_CACHE[cache_key] = enc
            return enc
        except Exception as exc:
            _TIKTOKEN_OFFLINE = True
            logger.warning(
                "tiktoken encoding unavailable offline; using 4-char token estimate fallback",
                encoding=cache_key,
                error=str(exc),
            )
            return None


def encode_tokens(text: str, model_name: str | None = None) -> list[int]:
    """Encode text to token ids using cached cl100k_base, or deterministic fallback offline."""
    if not text:
        return []
    enc = _get_tiktoken_encoder(model_name)
    if enc is not None:
        return list(enc.encode(text))
    # Offline deterministic fallback (~4 chars/token) so generation never aborts offline.
    return list(range(max(1, (len(text) + 3) // 4)))


def calculate_dynamic_num_ctx(
    context_str: str,
    system_prompt: str,
    query: str,
    max_output_tokens: int,
    provider: str | None = None,
    model: str | None = None,
    safety_margin: int = 512,
) -> int:
    """Calculate optimal num_ctx for the LLM call, clamped to provider limits."""
    cfg = get_model_config()

    total_input = (
        len(encode_tokens(context_str, model))
        + len(encode_tokens(system_prompt, model))
        + len(encode_tokens(query, model))
    )
    required_ctx = total_input + max_output_tokens + safety_margin

    active_provider = provider if provider is not None else cfg.llm_provider
    norm = normalize_provider(active_provider)
    if norm == "google_genai":
        norm = "gemini"

    provider_limits = {
        "ollama": cfg.num_ctx_for(model, "ollama"),
        "llama_cpp": cfg.num_ctx_for(model, "llama_cpp"),
        "mlx": cfg.num_ctx_for(model, "mlx"),
        "gemini": 1_000_000,
    }
    max_ctx = provider_limits.get(norm, cfg.local_llm_num_ctx)

    # Quantize local num_ctx to fixed buckets so single-token variations
    # (e.g. 1630 vs 1639) do not trigger Ollama runner reloads on every query.
    if norm in LOCAL_LLM_PROVIDERS:
        buckets = (1024, 2048, 3072, 4096, 6144, 8192, 12288, 16384, 32768)
        bucketed = next((b for b in buckets if b >= required_ctx), required_ctx)
        optimal_ctx = min(max(bucketed, 1024), max_ctx)
    else:
        optimal_ctx = min(max(required_ctx, 1024), max_ctx)
    if required_ctx > max_ctx and norm in LOCAL_LLM_PROVIDERS:
        logger.warning(
            "Context overflows provider window; evidence will be truncated",
            required_ctx=required_ctx,
            provider_max=max_ctx,
            provider=active_provider,
        )
    return optimal_ctx
