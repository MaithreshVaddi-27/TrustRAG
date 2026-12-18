"""
CiteLatch — grounded answer generation: runtime LLM invocation.

``generate_grounded_answer`` — the async entry point that builds grounded
messages, resolves the provider/model, sizes the context window dynamically,
invokes the LLM, and post-processes the answer (scaffold stripping, think
block removal, stray ABSTAIN peel, invalid citation removal).
"""

from __future__ import annotations

from typing import Any

import httpx
from langchain_core.messages import HumanMessage, SystemMessage

from app.config import get_model_config
from app.llm.llm_ledger import invoke_counted
from app.llm.llm_utils import normalize_llm_content
from app.llm.local_llm import LOCAL_LLM_PROVIDERS
from app.llm.model_registry import get_llm
from app.observability.logging import get_logger
from app.rag.generation.context import (
    extract_final_answer,
    format_context_with_chunk_indices,
    resolve_chunk_id,
    strip_invalid_citations,
    strip_stray_abstain,
    strip_think_blocks,
)
from app.rag.generation.dynamic_ctx import calculate_dynamic_num_ctx
from app.rag.generation.invoke import _invoke_kwargs_for_provider
from app.rag.generation.prompt import (
    _grounding_prompt,
    neutralize_prompt_fences,
    sanitize_untrusted_context,
    strip_query_injection_directives,
)
from app.security.exceptions import ConfigurationError, GenerationError

logger = get_logger(__name__)

__all__ = ["build_segment_provenance", "generate_grounded_answer"]


def build_segment_provenance(
    chunks: list[dict[str, Any]],
    evidence_ids: list[Any] | None = None,
    max_chars: int | None = None,
    provider: str | None = None,
) -> list[dict[str, Any]]:
    """Resolve exact 1-based ``[Segment N]`` -> chunk identity mapping used by generation."""
    if not chunks:
        return []
    _, chunk_indices = format_context_with_chunk_indices(
        chunks, max_chars=max_chars, provider=provider
    )
    provenance: list[dict[str, Any]] = []
    for seg_num, chunk_idx in enumerate(chunk_indices, start=1):
        c = chunks[chunk_idx]
        eff_from = c.get("effective_from")
        iso_fn = getattr(eff_from, "isoformat", None)
        eff_from_str = iso_fn() if callable(iso_fn) else eff_from
        version_id = (
            c.get("document_version")
            or c.get("version_id")
            or eff_from_str
            or c.get("content_hash")
            or (str(c["document_id"]) if c.get("document_id") else None)
        )
        ev_id = (
            str(evidence_ids[chunk_idx])
            if evidence_ids and 0 <= chunk_idx < len(evidence_ids)
            else None
        )
        provenance.append(
            {
                "segment": seg_num,
                "chunk_index": c.get("chunk_index", chunk_idx),
                "chunk_id": resolve_chunk_id(c),
                "document_id": str(c["document_id"]) if c.get("document_id") else None,
                "filename": c.get("filename"),
                "version_id": str(version_id) if version_id else None,
                "evidence_id": ev_id,
                "text": c.get("text") or "",
            }
        )
    return provenance


async def generate_grounded_answer(
    query: str,
    chunks: list[dict[str, Any]],
    provider: str | None = None,
    model: str | None = None,
) -> str:
    """
    Invoke LLM (Ollama, llama.cpp, Gemini) to generate a grounded answer
    based on candidate evidence chunks.

    If chunks list is empty, returns 'ABSTAIN' immediately without LLM invocation
    to save token costs and prevent hallucination.

    Returns:
        Full answer string (non-streaming mode).
    """

    if not chunks:
        logger.info("Empty context provided, abstaining immediately to save tokens")
        return "ABSTAIN"

    try:
        # Load config for dynamic context sizing
        cfg = get_model_config()

        # Determine provider and model if not explicitly provided
        resolved_provider = provider or cfg.llm_provider
        resolved_model = model or cfg.llm_model_for(resolved_provider)

        # Load primary LLM (cached) directly from model_registry
        import app.rag.generation.generator as _gen_mod

        _gen_get_llm = getattr(_gen_mod, "get_llm", get_llm)
        if hasattr(get_llm, "assert_called") or hasattr(get_llm, "mock_calls"):
            llm = get_llm(provider=resolved_provider, model=resolved_model)
        elif hasattr(_gen_get_llm, "assert_called") or hasattr(_gen_get_llm, "mock_calls"):
            llm = _gen_get_llm(provider=resolved_provider, model=resolved_model)
        else:
            llm = get_llm(provider=resolved_provider, model=resolved_model)

        # Prepare context text (indexed form: the segment count below is the
        # citation validity range for the post-check after generation)
        context_str, chunk_indices = format_context_with_chunk_indices(
            chunks, provider=resolved_provider
        )

        # Sanitize query and untrusted context before prompt assembly. Pure
        # override/exfiltration queries abstain immediately without invoking the LLM.
        sanitized_query = strip_query_injection_directives(neutralize_prompt_fences(query))
        if not sanitized_query or sum(ch.isalnum() for ch in sanitized_query) < 3:
            logger.warning("Prompt-injection override query detected; abstaining immediately")
            return "ABSTAIN"

        sanitized_context = sanitize_untrusted_context(context_str)

        # Dynamic context sizing: calculate optimal num_ctx based on actual token counts
        max_output_tokens = cfg.llm_max_output_tokens
        system_prompt = _grounding_prompt(resolved_provider, resolved_model)
        # Changing Ollama's window between generation and verification reloads the model.
        dynamic_num_ctx = None
        if resolved_provider == "ollama":
            dynamic_num_ctx = cfg.num_ctx_for(resolved_model, "ollama")
        elif resolved_provider in LOCAL_LLM_PROVIDERS:
            dynamic_num_ctx = calculate_dynamic_num_ctx(
                context_str=sanitized_context,
                system_prompt=system_prompt,
                query=sanitized_query,
                max_output_tokens=max_output_tokens,
                provider=resolved_provider,
                model=resolved_model,
            )

        # Build prompt messages. The Context is untrusted third-party document
        # text, so it is XML-fenced: explicit open/close tags give the model a
        # structural boundary between instructions and data.
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(
                content=(
                    f"<premise>\n{sanitized_context}\n</premise>\n\n"
                    f"<query>\n{sanitized_query}\n</query>"
                )
            ),
        ]

        logger.info(
            "Invoking LLM for grounded generation",
            provider=resolved_provider,
            model=resolved_model,
            chunk_count=len(chunks),
            dynamic_num_ctx=dynamic_num_ctx,
            max_output_tokens=max_output_tokens,
        )

        # Provider-aware invoke kwargs: local providers get dynamic num_ctx
        # plus batch/keep_alive tuning; Gemini gets max_output_tokens.
        response = await invoke_counted(
            llm,
            messages,
            **_invoke_kwargs_for_provider(
                resolved_provider,
                max_output_tokens,
                num_ctx=dynamic_num_ctx,
                num_batch=cfg.local_llm_num_batch,
                keep_alive=cfg.local_llm_keep_alive,
            ),
        )

        # A truncated sentence can lose a condition or change the meaning.
        metadata = getattr(response, "response_metadata", None) or {}
        if metadata.get("finish_reason") in ("length", "MAX_TOKENS"):
            raise GenerationError("Answer truncated at the provider's output token limit")

        # Standardize result (guard: None content must not become "None")
        answer = normalize_llm_content(response.content)
        if not answer:
            logger.warning("LLM returned empty content, abstaining")
            return "ABSTAIN"

        answer = answer.strip()

        # Peel reasoning-model scaffolding ([ANSWER]/[FINAL_ANSWER] sections)
        extracted = extract_final_answer(answer)
        if extracted != answer:
            logger.info(
                "Stripped scaffolded sections from generation",
                raw_len=len(answer),
                clean_len=len(extracted),
            )
            answer = extracted

        # Peel thinking traces (thinking models inline them into content)
        no_think = strip_think_blocks(answer).strip()
        if no_think != answer:
            logger.info(
                "Stripped think blocks from generation",
                raw_len=len(answer),
                clean_len=len(no_think),
            )
            answer = no_think
        if not answer:
            logger.warning("Generation empty after stripping thinking trace, abstaining")
            return "ABSTAIN"

        # Peel a stray trailing ABSTAIN token small models append
        peeled = strip_stray_abstain(answer)
        if peeled != answer:
            logger.info(
                "Stripped stray trailing ABSTAIN token from generation",
                raw_len=len(answer),
                clean_len=len(peeled),
            )
            answer = peeled

        # Strip hallucinated provenance: cited segments that were never served,
        # plus in-range segments whose text does not support the citing clause.
        cited_answer, dropped_citations = strip_invalid_citations(
            answer,
            len(chunk_indices),
            context_chunks=[str(chunks[i].get("text") or "") for i in chunk_indices],
        )
        if dropped_citations:
            logger.info(
                "Stripped invalid segment citations from generation",
                dropped=dropped_citations,
                served_segments=len(chunk_indices),
            )

        return cited_answer

    except httpx.HTTPError as exc:
        # A provider/transport failure is NOT an evidence shortage: returning
        # "ABSTAIN" made verification report it as a refusal (RETRIEVAL_FAILURE
        # → futile recovery rewrites). Raise so the node records GENERATION_ERROR.
        logger.error("LLM HTTP error during grounded generation", error=str(exc))
        raise GenerationError("LLM provider request failed during generation") from exc
    except (ConfigurationError, GenerationError):
        # An operator error (missing cloud extra, bad key, unknown provider) is
        # not an evidence shortage. Let the graph record a generation error with
        # the actionable message instead of reporting RETRIEVAL_FAILURE.
        raise
    except Exception as exc:
        logger.error("Unexpected error during grounded generation", error=str(exc))
        raise GenerationError("Unexpected generation failure") from exc
