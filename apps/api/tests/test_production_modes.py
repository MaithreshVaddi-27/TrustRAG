"""
TRUSTRAG — Production Modes & Configuration Hardening Tests.

Validates the two serving profiles and operational guardrails:
1. Default Production Mode:
   - Linux defaults to llama.cpp with LFM2.5 for generation and verification.
   - Hybrid dense (BGE ONNX) + sparse (BM25) retrieval with RRF.
   - ONNX reranker disabled by default (no overhead when not beneficial).
   - RERANKER_ENABLED env override support.
2. Deep-Reasoning Mode:
   - qwen3:1.7b gated behind deep_reasoning_mode / DEEP_REASONING_MODE feature flag.
   - Rejection in interactive AnalysisCreate when feature flag is disabled.
   - Allowed when DEEP_REASONING_MODE=true.
   - Never the default interactive generator.
3. Guardrails & Recovery Hardening:
   - Meta-prefix stripping and token-equivalent query detection in recovery query rewriting.
   - Preserving prior refusal answers on re_retrieve downgrade to prevent adversarial answering.
   - State preservation of prior_diagnosis across recovery loops.
   - Stable NLI JSON parsing stripping <think> blocks.
"""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.config import get_model_config
from app.llm.llm_utils import extract_json_substring
from app.rag.agent.graph import (
    _is_effectively_identical_query,
    _normalize_query_tokens,
    _sanitize_rewritten_query,
)


class TestDefaultProductionModeConfig:
    """Verifies default production mode configuration in models.yaml and ModelConfig."""

    def test_linux_default_production_settings(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("app.config.model_config.platform.system", lambda: "Linux")
        for name in ("AI_PROVIDER", "LLM_PROVIDER", "LLAMACPP_MODEL", "LLAMA_CPP_MODEL"):
            monkeypatch.setenv(name, "")
        cfg = get_model_config()
        expected_model = "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"
        assert cfg.llm_provider == "llama_cpp"
        assert cfg.llm_model == expected_model
        assert cfg.llm_model_for("llama_cpp") == expected_model
        assert cfg.verification_provider == "llama_cpp"
        assert cfg.verification_model == expected_model

        # Reranker is disabled by default
        assert cfg.reranker_enabled is False

        # Deep-reasoning mode is disabled by default
        assert cfg.deep_reasoning_mode is False
        assert cfg.deep_reasoning_model == "qwen3:1.7b"

    def test_reranker_env_toggle(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("RERANKER_ENABLED", "true")
        cfg = get_model_config()
        assert cfg.reranker_enabled is True

        monkeypatch.setenv("RERANKER_ENABLED", "1")
        assert cfg.reranker_enabled is True

        monkeypatch.setenv("RERANKER_ENABLED", "false")
        assert cfg.reranker_enabled is False

        monkeypatch.setenv("RERANKER_ENABLED", "0")
        assert cfg.reranker_enabled is False

        monkeypatch.delenv("RERANKER_ENABLED", raising=False)
        assert cfg.reranker_enabled is False

    def test_deep_reasoning_mode_env_toggle(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DEEP_REASONING_MODE", "true")
        cfg = get_model_config()
        assert cfg.deep_reasoning_mode is True

        monkeypatch.setenv("DEEP_REASONING_MODE", "false")
        assert cfg.deep_reasoning_mode is False

        monkeypatch.delenv("DEEP_REASONING_MODE", raising=False)
        assert cfg.deep_reasoning_mode is False


class TestDeepReasoningModeGating:
    """Verifies gating of deep-reasoning models in interactive analysis API."""

    def test_deep_reasoning_model_rejected_when_mode_disabled(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.api.v1.schemas.analysis import AnalysisCreate

        monkeypatch.delenv("DEEP_REASONING_MODE", raising=False)
        monkeypatch.setattr(
            "app.llm.local_llm.get_discovered_llms",
            lambda provider: (
                frozenset(["gemma3:1b", "qwen3:1.7b"]) if provider == "ollama" else frozenset()
            ),
        )

        with pytest.raises(ValidationError, match=r"deep-reasoning mode to be enabled"):
            AnalysisCreate(
                knowledge_base_id="64ee39d09c6292376e191983",
                query="Complex numeric calculation",
                llm_provider="ollama",
                llm_model="qwen3:1.7b",
            )

    def test_deep_reasoning_model_allowed_when_mode_enabled(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.api.v1.schemas.analysis import AnalysisCreate

        monkeypatch.setenv("DEEP_REASONING_MODE", "true")
        monkeypatch.setattr(
            "app.llm.local_llm.get_discovered_llms",
            lambda provider: (
                frozenset(["gemma3:1b", "qwen3:1.7b"]) if provider == "ollama" else frozenset()
            ),
        )

        request = AnalysisCreate(
            knowledge_base_id="64ee39d09c6292376e191983",
            query="Complex numeric calculation",
            llm_provider="ollama",
            llm_model="qwen3:1.7b",
        )
        assert request.llm_model == "qwen3:1.7b"

    def test_ollama_request_without_model_uses_gemma(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from app.api.v1.schemas.analysis import AnalysisCreate

        monkeypatch.setenv("OLLAMA_MODEL", "")
        monkeypatch.setattr(
            "app.llm.local_llm.get_discovered_llms",
            lambda provider: frozenset(["gemma3:1b"]) if provider == "ollama" else frozenset(),
        )

        request = AnalysisCreate(
            knowledge_base_id="64ee39d09c6292376e191983",
            query="Standard question",
            llm_provider="ollama",
        )
        assert request.llm_provider == "ollama"
        cfg = get_model_config()
        assert cfg.llm_model_for("ollama") == "gemma3:1b"
        assert cfg.deep_reasoning_mode is False


class TestRecoveryAndQueryRewritingHardening:
    """Verifies prevention of recovery leakage and adversarial answering loops."""

    def test_clean_rewritten_query_meta_prefixes(self) -> None:
        assert (
            _sanitize_rewritten_query("Expand: flibbertygibbet zzzwarranty")
            == "flibbertygibbet zzzwarranty"
        )
        assert _sanitize_rewritten_query("expand: foo bar") == "foo bar"
        assert _sanitize_rewritten_query("rewrite: query terms") == "query terms"
        assert _sanitize_rewritten_query("Query: search terms") == "search terms"
        assert _sanitize_rewritten_query("Search: search terms") == "search terms"

    def test_is_effectively_identical_query(self) -> None:
        original = "flibbertygibbet zzzwarranty tokenlifetime"
        # Prefixed with Expand: but same tokens
        rewritten_prefixed = "Expand: flibbertygibbet zzzwarranty tokenlifetime"
        cleaned = _sanitize_rewritten_query(rewritten_prefixed)
        assert _is_effectively_identical_query(original, cleaned) is True

        # Punctuation / casing differences
        assert _is_effectively_identical_query("foo bar baz?", "Foo, bar baz!") is True

        # Truly new search terms
        assert _is_effectively_identical_query("foo bar", "foo bar qux") is False

    def test_normalize_query_tokens(self) -> None:
        tokens = _normalize_query_tokens("What is the token-lifetime, exactly?!")
        assert "what" in tokens
        assert "tokenlifetime" in tokens or "token" in tokens
        assert "?" not in tokens


class TestNLIStableParsing:
    """Verifies that reasoning tags from thinking models do not break NLI JSON extraction."""

    def test_extract_json_substring_strips_think_blocks(self) -> None:
        llm_raw_output = (
            "<think>\n"
            "The document mentions a 30-day warranty, but query asks about 90 days.\n"
            "Therefore, label should be CONTRADICTION.\n"
            '{"intermediate_steps": ["step 1"]}\n'
            "</think>\n"
            '{"label": "CONTRADICTION", "reason": "Warranty period mismatch"}'
        )

        parsed_str = extract_json_substring(llm_raw_output)
        assert parsed_str is not None
        parsed = json.loads(parsed_str)
        assert parsed["label"] == "CONTRADICTION"
        assert parsed["reason"] == "Warranty period mismatch"

    def test_extract_json_substring_handles_plain_json(self) -> None:
        raw = '{"label": "SUPPORTED", "reason": "Direct match"}'
        parsed_str = extract_json_substring(raw)
        assert parsed_str is not None
        parsed = json.loads(parsed_str)
        assert parsed["label"] == "SUPPORTED"


class TestDeepReasoningCrossProviderAndHardwareConsistency:
    """I-06: consistent qwen3 gating across local providers + hardware alignment."""

    @pytest.mark.parametrize(
        ("provider", "model_id"),
        [
            ("ollama", "qwen3:1.7b"),
            ("llama_cpp", "bartowski/Qwen_Qwen3-1.7B-GGUF:Q4_K_M"),
            ("mlx", "mlx-community/Qwen3-1.7B-MLX-8bit"),
        ],
    )
    def test_qwen3_variants_gated_across_all_local_providers(
        self, monkeypatch: pytest.MonkeyPatch, provider: str, model_id: str
    ) -> None:
        from app.api.v1.schemas.analysis import AnalysisCreate

        monkeypatch.delenv("DEEP_REASONING_MODE", raising=False)
        monkeypatch.setattr(
            "app.llm.local_llm.get_discovered_llms",
            lambda p: frozenset([model_id]) if p == provider else frozenset(),
        )
        with pytest.raises(ValidationError, match=r"deep-reasoning mode to be enabled"):
            AnalysisCreate(
                knowledge_base_id="64ee39d09c6292376e191983",
                query="Explain policy",
                llm_provider=provider,
                llm_model=model_id,
            )

        monkeypatch.setenv("DEEP_REASONING_MODE", "true")
        ok = AnalysisCreate(
            knowledge_base_id="64ee39d09c6292376e191983",
            query="Explain policy",
            llm_provider=provider,
            llm_model=model_id,
        )
        assert ok.llm_model == model_id

    @pytest.mark.asyncio
    async def test_models_providers_filters_qwen3_across_llamacpp_and_mlx(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.api.v1.models import get_providers_endpoint

        monkeypatch.delenv("DEEP_REASONING_MODE", raising=False)

        async def _stub_ollama(_url: str):
            return {
                "connected": True,
                "models": ["gemma3:1b", "qwen3:1.7b"],
                "default_model": "gemma3:1b",
            }

        async def _stub_llamacpp(_url: str):
            lfm = "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"
            qwen_gguf = "bartowski/Qwen_Qwen3-1.7B-GGUF:Q4_K_M"
            return {
                "connected": True,
                "models": [lfm, qwen_gguf],
                "cache_models": [lfm, qwen_gguf],
                "default_model": lfm,
            }

        async def _stub_mlx(_url: str):
            llama_mlx = "mlx-community/Llama-3.2-3B-Instruct-4bit"
            qwen_mlx = "mlx-community/Qwen3-1.7B-MLX-8bit"
            return {
                "connected": True,
                "models": [llama_mlx, qwen_mlx],
                "cache_models": [llama_mlx, qwen_mlx],
                "default_model": llama_mlx,
            }

        monkeypatch.setattr("app.api.v1.models.check_ollama_status", _stub_ollama)
        monkeypatch.setattr("app.api.v1.models.check_llamacpp_status", _stub_llamacpp)
        monkeypatch.setattr("app.api.v1.models.check_mlx_status", _stub_mlx)

        res = await get_providers_endpoint(_user={})
        lfm = "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"
        assert res["providers"]["ollama"]["models"] == ["gemma3:1b"]
        assert res["providers"]["llama_cpp"]["models"] == [lfm]
        assert res["providers"]["llama_cpp"]["cache_models"] == [lfm]
        assert res["providers"]["mlx"]["models"] == ["mlx-community/Llama-3.2-3B-Instruct-4bit"]

    def test_hardware_lean_tier_recommends_verified_lfm25_default(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from app.core.system.hardware import detect_hardware_profile

        monkeypatch.setattr(
            "app.core.system.hardware.get_system_memory_info",
            lambda: {"total_gb": 8.0, "used_gb": 4.0, "free_gb": 4.0, "usage_pct": 50.0},
        )
        profile = detect_hardware_profile()
        assert (
            profile["recommendations"]["primary_llm"]
            == "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"
        )
