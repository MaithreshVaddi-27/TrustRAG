"""
Unit tests for the grounded answer generation module.
"""

from __future__ import annotations

import re
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.rag.generation.generator import (
    format_context,
    format_context_with_chunk_indices,
    generate_grounded_answer,
    strip_stray_abstain,
    strip_think_blocks,
)


def test_context_formatting():
    chunks = [
        {"filename": "doc1.txt", "page": 2, "text": "This is sample context segment 1"},
        {"filename": "doc2.txt", "page": 4, "text": "This is sample context segment 2"},
    ]
    formatted = format_context(chunks)

    assert "[Source: doc1.txt, Page 2]" in formatted
    assert "This is sample context segment 1" in formatted
    assert "[Source: doc2.txt, Page 4]" in formatted


def test_context_format_is_byte_stable_regardless_of_input_order():
    """OPT-H11: identical chunks in any provider order must produce an
    identical byte string so repeated queries hit Ollama's KV cache."""
    chunk_a = {"filename": "doc_a.txt", "page": 1, "text": "Alpha facts about the policy."}
    chunk_b = {"filename": "doc_b.txt", "page": 7, "text": "Beta facts about the policy."}

    first = format_context([chunk_a, chunk_b])
    # Same documents, retrieved in the opposite order by the hybrid provider.
    second = format_context([chunk_b, chunk_a])

    assert first == second
    assert "Alpha facts" in first and "Beta facts" in first


def test_context_format_orders_by_score_then_text():
    """Higher-scoring chunks are always emitted first so the most relevant
    evidence forms a stable prompt prefix."""
    low = {"filename": "doc.txt", "page": 1, "text": "low relevance chunk text", "rrf_score": 0.2}
    high = {"filename": "doc.txt", "page": 2, "text": "high relevance chunk text", "rrf_score": 0.9}

    formatted = format_context([low, high])
    assert formatted.index("high relevance") < formatted.index("low relevance")


def test_context_format_returns_original_chunk_indexes_after_sort_and_dedup():
    """NLI segment numbers must map back to the evidence list positions."""
    low = {
        "filename": "doc-low.txt",
        "page": 1,
        "text": "Revenue disclosure uses the local fiscal reporting calendar.",
        "rrf_score": 0.1,
    }
    duplicate_low = dict(low)
    high = {
        "filename": "doc-high.txt",
        "page": 2,
        "text": "The approved policy permits records within thirty days.",
        "rrf_score": 0.9,
    }

    context, chunk_indices = format_context_with_chunk_indices([low, duplicate_low, high])

    assert "Segment 1" in context
    assert "high.txt" in context
    assert chunk_indices == [2, 0]


def test_context_segment_numbers_align_with_chunk_indices_under_truncation():
    """When the char budget forces trailing segments out, the kept segments must
    be numbered 1..N contiguous and stay index-aligned so the verifier can map
    NLI segment numbers onto the right evidence IDs."""
    chunks = [
        {
            "filename": f"doc{i}.txt",
            "page": 1,
            "text": f"Keyword unique {i} " * 10,
            "rrf_score": 0.9,
        }
        for i in range(3)
    ]

    context, chunk_indices = format_context_with_chunk_indices(chunks, max_chars=120)

    assert chunk_indices, "at least one segment must survive a small budget"
    # Every surviving segment must be present exactly once, numbered 1..N.
    segment_numbers = sorted(int(m.group(1)) for m in re.finditer(r"Segment (\d+)", context))
    assert segment_numbers == list(range(1, len(chunk_indices) + 1))


@pytest.mark.asyncio
async def test_generation_abstention_on_empty_context():
    # Enforces immediate abstention without calling LLM when no segments are available
    answer = await generate_grounded_answer("test query", [])
    assert answer == "ABSTAIN"


@patch("app.rag.generation.generator.get_llm")
@pytest.mark.asyncio
async def test_generation_successful_call(mock_get_llm):
    # Mock LangChain ChatGoogleGenerativeAI call
    mock_llm = MagicMock()
    mock_response = MagicMock()
    mock_response.content = "Grounded answer text."
    mock_llm.ainvoke = AsyncMock(return_value=mock_response)
    mock_get_llm.return_value = mock_llm

    chunks = [{"filename": "doc.txt", "page": 1, "text": "Factual segment content."}]

    answer = await generate_grounded_answer("Is there matching info?", chunks)

    assert answer == "Grounded answer text."
    mock_llm.ainvoke.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("09:30\n", "09:30"),
        ("09:30\nABSTAIN.", "09:30"),
        ("ABSTAIN\nsee above", "ABSTAIN"),
        ("", "ABSTAIN"),
    ],
)
async def test_ollama_generation_preserves_concise_answers(content, expected):
    from app.config import get_model_config

    with patch("app.rag.generation.generator.get_llm") as get_llm:
        get_llm.return_value.ainvoke = AsyncMock(return_value=MagicMock(content=content))
        answer = await generate_grounded_answer(
            "When does the festival open?",
            [{"filename": "guide.txt", "page": 1, "text": "The festival opens at 09:30."}],
            provider="ollama",
            model="gemma3:1b",
        )
    assert answer == expected
    assert get_llm.return_value.ainvoke.await_args.kwargs[
        "num_ctx"
    ] == get_model_config().num_ctx_for("gemma3:1b", "ollama")


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["length", "MAX_TOKENS"])
async def test_truncated_answer_is_a_generation_error(reason):
    from app.security.exceptions import GenerationError

    response = MagicMock(
        content="Always allowed unless", response_metadata={"finish_reason": reason}
    )
    with patch("app.rag.generation.generator.get_llm") as get_llm:
        get_llm.return_value.ainvoke = AsyncMock(return_value=response)
        with pytest.raises(GenerationError, match="truncated"):
            await generate_grounded_answer("Is it allowed?", [{"text": "Allowed unless closed."}])


def test_strip_stray_abstain_matrix():
    """Trailing bare ABSTAIN (small-model habit) is peeled, never content."""
    good = "Records are available for 45 days with processing in a week."
    assert strip_stray_abstain(f"{good}\nABSTAIN") == good
    assert strip_stray_abstain(f"{good}    ABSTAIN") == good
    assert strip_stray_abstain(f"{good}\nABSTAIN.") == good
    assert strip_stray_abstain(f"{good}\nABSTAIN ABSTAIN") == good
    assert strip_stray_abstain("ABSTAIN") == "ABSTAIN"
    assert strip_stray_abstain("  ABSTAIN  ") == "ABSTAIN"
    assert strip_stray_abstain("") == ""
    # Lowercase prose endings are content and must survive.
    assert strip_stray_abstain("Voters have the right to abstain.") == (
        "Voters have the right to abstain."
    )
    # Nothing substantive left behind the token means genuine refusal.
    assert strip_stray_abstain("ABSTAIN\nsee above") == "ABSTAIN"
    assert strip_stray_abstain("ABSTAIN [Segment 3]") == "ABSTAIN"
    assert strip_stray_abstain("ABSTAIN: The premise omits this detail.") == "ABSTAIN"
    assert strip_stray_abstain("ABSTAIN [Segment N: 1] \n\nNo details given.") == "ABSTAIN"
    assert strip_stray_abstain("ABSTAIN is an option.") == "ABSTAIN is an option."
    assert strip_stray_abstain(f"{good}\n- ABSTAIN [Segment 3]") == good


def test_abstain_with_segment_citation_is_refusal_and_gibberish_not_responsive():
    from app.rag.verification.verdict import (
        ReliabilityStatus,
        Thresholds,
        compute_verdict,
        is_refusal_answer,
        is_responsive_answer,
    )

    assert is_refusal_answer("ABSTAIN [Segment 3]") is True
    verdict = compute_verdict(
        supported=0,
        contradicted=0,
        neutral=0,
        total=0,
        thresholds=Thresholds(
            minimum_evidence_coverage=0.8,
            maximum_contradiction_rate=0.2,
            abstain_below=0.5,
        ),
        answer="ABSTAIN [Segment 3]",
        query="What is the Wi-Fi password?",
    )
    assert verdict.reliability_status == ReliabilityStatus.ABSTAINED
    assert (
        is_responsive_answer(
            "flibbertygibbet zzzwarranty tokenlifetime",
            "- Default token lifetime is 30 days.",
        )
        is False
    )


def test_strip_think_blocks_matrix():
    """Thinking traces must never reach decomposition/NLI or the UI."""
    answer = "The capital is Paris [Segment 1]."
    assert strip_think_blocks(f"<think>Let me reason.</think>\n\n{answer}") == f"\n\n{answer}"
    assert strip_think_blocks(f"{answer}\n<thinking>hmm</thinking>") == f"{answer}\n"
    # Unclosed trailing opener (cut mid-thought): drop it and everything after.
    assert strip_think_blocks(f"{answer}\n<think>unfinished") == f"{answer}\n"
    # Case-insensitive + attributes.
    assert strip_think_blocks('<THINK name="x">t</THINK>' + answer) == answer
    # No markers: byte-identical passthrough.
    assert strip_think_blocks(answer) == answer
    assert strip_think_blocks("") == ""
    # Prose mentioning "think" without tags survives.
    assert strip_think_blocks("I think this is right.") == "I think this is right."


def test_format_dedupes_punctuation_variants():
    """Boundary variants ('mined. in' vs 'mined in') must not consume budget twice."""
    base = (
        "the knowledge that can be extracted from these relationals depends on how "
        "well they match with the domain knowledge and the kinds of patterns to be mined"
    )
    chunks = [
        {
            "text": base + " in this phase we need to handle missing values.",
            "filename": "d.pdf",
            "page": 24,
        },
        {
            "text": base + ". in this phase we need to handle missing values.",
            "filename": "d.pdf",
            "page": 25,
        },
        {
            "text": "entirely different content about indexing and retrieval here.",
            "filename": "d.pdf",
            "page": 26,
        },
    ]
    context, indices = format_context_with_chunk_indices(chunks, max_chars=10000)
    assert len(indices) == 2
    assert "Segment 3" not in context


def test_strip_citation_markers_removes_all_refs():
    from app.rag.generation.generator import strip_citation_markers

    raw = (
        "### Contents\n"
        "The knowledge base holds domain knowledge [Segment 2].\n"
        "* **Concept hierarchies:** organize attributes [Segment 6].\n"
        "* **User beliefs:** assess interestingness [Segment 6]."
    )
    cleaned = strip_citation_markers(raw)

    assert "[Segment" not in cleaned
    assert "Segment 2" not in cleaned
    # Prose and markdown structure survive; no double spaces or dangling spaces
    assert "### Contents" in cleaned
    assert "holds domain knowledge." in cleaned
    assert "**Concept hierarchies:** organize attributes." in cleaned
    assert "  " not in cleaned
    assert " ." not in cleaned


def test_strip_citation_markers_is_noop_without_markers():
    from app.rag.generation.generator import strip_citation_markers

    plain = "### Answer\nA grounded sentence with no refs.\n* bullet two"
    assert strip_citation_markers(plain) == plain
    assert strip_citation_markers("") == ""


def test_strip_citation_markers_leaves_bracketless_prose():
    from app.rag.generation.generator import strip_citation_markers

    # Only the bracketed form is provenance; prose mentions are real content.
    text = "Segment 2 states that patterns must be interesting [Segment 3]."
    cleaned = strip_citation_markers(text)
    assert "Segment 2 states" in cleaned
    assert "[Segment 3]" not in cleaned


def test_build_segment_provenance_preserves_score_order_and_identity():
    from bson import ObjectId

    from app.rag.generation.generator import build_segment_provenance

    ev_a = ObjectId()
    ev_b = ObjectId()
    chunks = [
        {
            "chunk_id": "c-low",
            "document_id": "doc-low",
            "filename": "old.txt",
            "version_id": "2025",
            "chunk_index": 0,
            "rrf_score": 0.1,
            "text": "Default token lifetime: 14 days.",
        },
        {
            "chunk_id": "c-high",
            "document_id": "doc-high",
            "filename": "current.txt",
            "version_id": "2026",
            "chunk_index": 1,
            "rrf_score": 0.9,
            "text": "Default token lifetime: 30 days.",
        },
    ]
    prov = build_segment_provenance(chunks, [ev_a, ev_b])
    assert [p["segment"] for p in prov] == [1, 2]
    assert prov[0]["chunk_id"] == "c-high"
    assert prov[0]["evidence_id"] == str(ev_b)
    assert prov[0]["version_id"] == "2026"
    assert prov[1]["chunk_id"] == "c-low"
    assert prov[1]["evidence_id"] == str(ev_a)


@pytest.mark.asyncio
async def test_gemini_override_uses_cloud_evidence_budget_without_local_tokenization():
    from app.rag.generation import runtime

    chunks = [
        {"text": "Returns are free.", "rrf_score": 2},
        {"text": "Unused helmets qualify for 30 days.", "rrf_score": 1},
    ]
    llm = MagicMock()
    llm.ainvoke = AsyncMock(return_value=MagicMock(content="ABSTAIN"))
    with (
        patch.object(runtime, "get_llm", return_value=llm),
        patch.object(runtime, "calculate_dynamic_num_ctx") as size,
        patch.object(
            runtime.get_model_config(),
            "evidence_budget_chars",
            side_effect=lambda provider: 500 if provider == "gemini" else 70,
        ),
    ):
        await generate_grounded_answer("How many days?", chunks, provider="gemini")
        context = format_context(chunks, provider="gemini")
        assert "30 days" in context
        assert context in llm.ainvoke.await_args.args[0][1].content
        assert len(runtime.build_segment_provenance(chunks, provider="gemini")) == 2
    size.assert_not_called()


@pytest.mark.asyncio
async def test_hidden_chunk_tail_cannot_supply_a_citation():
    from app.rag.generation import runtime

    chunks = [{"text": "Storage policy " * 20 + "Backups expire after 7 days."}]
    llm = MagicMock()
    llm.ainvoke = AsyncMock(
        return_value=MagicMock(content="Backups expire after 7 days [Segment 1].")
    )
    with (
        patch.object(runtime, "get_llm", return_value=llm),
        patch.object(runtime.get_model_config(), "evidence_budget_chars", return_value=120),
    ):
        answer = await generate_grounded_answer(
            "When do backups expire?", chunks, provider="gemini"
        )
        context = format_context(chunks, provider="gemini")
        segment = runtime.build_segment_provenance(chunks, provider="gemini")[0]
    assert "7 days" not in context
    assert "[Segment 1]" not in answer
    assert len(context) <= 120
    assert segment["text"] == context.split("\n", 1)[1]
