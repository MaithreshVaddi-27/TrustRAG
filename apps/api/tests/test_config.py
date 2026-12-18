"""
CiteLatch — Configuration and settings unit tests.

Tests for:
  - models.yaml loads and validates correctly
  - ModelConfig exposes correct values
  - Settings rejects invalid/missing required fields
  - No secrets leaked in config snapshot
"""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

# ─── Path to actual models.yaml ───────────────────────────────────────────────

_API_ROOT = Path(__file__).resolve().parents[1]
_MODELS_YAML = _API_ROOT / "config" / "models.yaml"


# ─── ModelConfig tests ────────────────────────────────────────────────────────


class TestModelsYaml:
    def test_models_yaml_exists(self) -> None:
        assert _MODELS_YAML.exists(), f"models.yaml not found at {_MODELS_YAML}"

    def test_models_yaml_is_valid_yaml(self) -> None:
        with _MODELS_YAML.open() as f:
            data = yaml.safe_load(f)
        assert isinstance(data, dict), "models.yaml must be a YAML mapping"

    def test_required_sections_present(self) -> None:
        with _MODELS_YAML.open() as f:
            data = yaml.safe_load(f)

        required = [
            "llm",
            "embedding",
            "verification",
            "retrieval",
            "reliability",
            "recovery",
            "runtime",
        ]
        for section in required:
            assert section in data, f"Missing required section '{section}' in models.yaml"

    def test_no_secrets_in_models_yaml(self) -> None:
        """Ensure no API keys or credentials are present in models.yaml."""
        with _MODELS_YAML.open() as f:
            content = f.read()

        forbidden_patterns = [
            "api_key",
            "API_KEY",
            "password",
            "secret",
            "mongodb+srv",
            "AIza",  # Google API key prefix
        ]
        for pattern in forbidden_patterns:
            assert pattern not in content, (
                f"Potential secret found in models.yaml: '{pattern}'. Secrets belong in .env only."
            )

    def test_embedding_dimensionality_is_positive_int(self) -> None:
        with _MODELS_YAML.open() as f:
            data = yaml.safe_load(f)
        dim = data["embedding"]["output_dimensionality"]
        assert isinstance(dim, int) and dim > 0

    def test_reliability_thresholds_in_range(self) -> None:
        with _MODELS_YAML.open() as f:
            data = yaml.safe_load(f)
        r = data["reliability"]
        assert 0 < r["minimum_evidence_coverage"] <= 1.0
        assert 0 <= r["maximum_contradiction_rate"] < 1.0
        assert 0 < r["abstain_below"] < 1.0

    def test_recovery_max_attempts_positive(self) -> None:
        with _MODELS_YAML.open() as f:
            data = yaml.safe_load(f)
        assert data["recovery"]["max_recovery_attempts"] > 0

    def test_config_version_present(self) -> None:
        with _MODELS_YAML.open() as f:
            data = yaml.safe_load(f)
        assert "config_version" in data["runtime"]
        assert data["runtime"]["config_version"]  # Not empty


class TestModelConfig:
    """Tests for the ModelConfig wrapper."""

    def _make_config(self):
        from app.config import ModelConfig

        with _MODELS_YAML.open() as f:
            data = yaml.safe_load(f)
        return ModelConfig(data)

    def test_llm_model_not_empty(self) -> None:
        cfg = self._make_config()
        assert cfg.llm_model and len(cfg.llm_model) > 0

    def test_embedding_model_not_empty(self) -> None:
        cfg = self._make_config()
        assert cfg.embedding_model and len(cfg.embedding_model) > 0

    def test_embedding_dimensionality_matches_yaml(self, monkeypatch) -> None:
        # Isolate from developer .env so EMBEDDING_DIM overrides can't flip this.
        monkeypatch.delenv("EMBEDDING_DIM", raising=False)
        monkeypatch.delenv("EMBEDDING_DIMENSIONALITY", raising=False)
        cfg = self._make_config()
        with _MODELS_YAML.open() as f:
            expected = int(yaml.safe_load(f)["embedding"]["output_dimensionality"])
        assert cfg.embedding_dimensionality == expected

    def test_abstain_below_is_float(self) -> None:
        cfg = self._make_config()
        assert isinstance(cfg.abstain_below, float)

    def test_snapshot_contains_no_secrets(self) -> None:
        cfg = self._make_config()
        snapshot = cfg.as_snapshot()
        forbidden = {"api_key", "secret", "password", "token"}
        for key in snapshot:
            assert key.lower() not in forbidden, f"Sensitive key '{key}' in snapshot"

    def test_snapshot_contains_config_version(self) -> None:
        cfg = self._make_config()
        snapshot = cfg.as_snapshot()
        assert "config_version" in snapshot
        assert snapshot["config_version"]

    def test_missing_required_key_raises(self) -> None:
        from app.config import ModelConfig

        incomplete = {"runtime": {"config_version": "1.0"}}
        cfg = ModelConfig(incomplete)
        with pytest.raises(KeyError):
            _ = cfg.llm_model

    def test_max_recovery_attempts_bounded(self) -> None:
        cfg = self._make_config()
        # Spec: prevent infinite loops — must be a small positive number
        assert 0 < cfg.max_recovery_attempts <= 10

    def test_kv_cache_quantization_default_is_coherent(self, monkeypatch) -> None:
        """The code fallback must match models.yaml and hardware.py (q8_0).

        A missing yaml key used to fall back to q4_0 here while the launcher
        and the docs both said q8_0 — three layers, two defaults. Regression
        guard for that drift.
        """
        from app.config import ModelConfig

        monkeypatch.delenv("KV_CACHE_QUANTIZATION", raising=False)
        data = {"runtime": {"config_version": "test"}, "optimization": {}}
        assert ModelConfig(data).kv_cache_quantization == "q8_0"

    def test_kv_cache_quantization_matches_yaml(self, monkeypatch) -> None:
        """The shipped config is the single source of truth for the value."""
        monkeypatch.delenv("KV_CACHE_QUANTIZATION", raising=False)
        cfg = self._make_config()
        with _MODELS_YAML.open() as f:
            expected = yaml.safe_load(f)["optimization"]["kv_cache_quantization"]
        assert cfg.kv_cache_quantization == expected

    @pytest.mark.parametrize(
        ("system", "machine", "provider", "model"),
        [
            ("Darwin", "arm64", "mlx", "mlx-community/Llama-3.2-3B-Instruct-4bit"),
            ("Darwin", "x86_64", "llama_cpp", "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"),
            ("Windows", "AMD64", "llama_cpp", "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"),
            ("Linux", "aarch64", "llama_cpp", "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"),
            ("Linux", "x86_64", "llama_cpp", "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M"),
        ],
    )
    def test_shipped_provider_and_model_defaults(
        self, monkeypatch, system, machine, provider, model
    ):
        monkeypatch.setattr("platform.system", lambda: system)
        monkeypatch.setattr("platform.machine", lambda: machine)
        for var in (
            "AI_PROVIDER",
            "LLM_PROVIDER",
            "MLX_MODEL",
            "OLLAMA_MODEL",
            "LLAMACPP_MODEL",
            "LLAMA_CPP_MODEL",
        ):
            monkeypatch.setenv(var, "")
        cfg = self._make_config()
        assert (cfg.llm_provider, cfg.llm_model) == (provider, model)
        assert (cfg.verification_provider, cfg.verification_model) == (provider, model)

    def test_explicit_provider_and_model_override_host_defaults(self, monkeypatch):
        from app.config import ModelConfig

        monkeypatch.setattr("platform.system", lambda: "Darwin")
        monkeypatch.setattr("platform.machine", lambda: "arm64")
        monkeypatch.setenv("AI_PROVIDER", " ")
        monkeypatch.setenv("LLM_PROVIDER", "")
        with _MODELS_YAML.open() as f:
            data = yaml.safe_load(f)
        data["llm"]["provider"] = "ollama"
        data["verification"]["provider"] = "llama-cpp"
        cfg = ModelConfig(data)
        assert cfg.llm_provider == "ollama"
        assert cfg.verification_provider == "llama_cpp"
        monkeypatch.setenv("LLM_PROVIDER", "llamacpp")
        monkeypatch.setenv("LLAMACPP_MODEL", "")
        monkeypatch.setenv("LLAMA_CPP_MODEL", "custom-gguf")
        assert (cfg.llm_provider, cfg.llm_model) == ("llama_cpp", "custom-gguf")
        assert (cfg.verification_provider, cfg.verification_model) == ("llama_cpp", "custom-gguf")
        monkeypatch.setenv("AI_PROVIDER", "OLLAMA")
        monkeypatch.setenv("OLLAMA_MODEL", "custom:tag")
        assert (cfg.llm_provider, cfg.llm_model) == ("ollama", "custom:tag")
        assert (cfg.verification_provider, cfg.verification_model) == ("ollama", "custom:tag")

    def test_mlx_model_for_env_override_wins(self, monkeypatch) -> None:
        """MLX_MODEL env beats the yaml default (exact id the server serves)."""
        monkeypatch.setenv("MLX_MODEL", "mlx-community/LFM2.5-1.2B-Instruct-4bit")
        cfg = self._make_config()
        assert cfg.llm_model_for("mlx") == "mlx-community/LFM2.5-1.2B-Instruct-4bit"
        assert cfg.verification_model_for("mlx") == "mlx-community/LFM2.5-1.2B-Instruct-4bit"

    def test_mlx_verifier_is_separate_from_generator_and_cloud(self, monkeypatch) -> None:
        from app.llm import model_registry

        monkeypatch.setenv("MLX_MODEL", "generator")
        monkeypatch.setenv("VERIFICATION_MODEL", "cloud")
        monkeypatch.setenv("MLX_VERIFICATION_MODEL", " verifier ")
        cfg = self._make_config()
        assert cfg.llm_model_for("mlx") == "generator"
        assert cfg.verification_model_for("mlx") == "verifier"
        monkeypatch.setattr(model_registry, "_create_llm", lambda **kwargs: kwargs["model"])
        assert model_registry.get_verification_model("mlx") == "verifier"
        assert model_registry.get_verification_model("mlx", "other") == "other"
        monkeypatch.setenv("MLX_VERIFICATION_MODEL", " ")
        assert cfg.verification_model_for("mlx") == "generator"

    def test_mlx_base_url_default_and_env(self, monkeypatch) -> None:
        """MLX uses dedicated port 8080; env overrides it."""
        from app.config.settings import get_settings

        # Fresh read per call: no reload dance needed between env states.
        monkeypatch.delenv("MLX_BASE_URL", raising=False)
        assert get_settings().mlx_base_url == "http://127.0.0.1:8080/v1"
        monkeypatch.setenv("MLX_BASE_URL", "http://127.0.0.1:8091/v1")
        assert get_settings().mlx_base_url == "http://127.0.0.1:8091/v1"

    def test_eval_arm_switches_default_on(self, monkeypatch) -> None:
        """E0 arms default to production behavior; env turns them off."""
        for var in ("VERIFICATION_ENABLED", "TEMPORAL_FILTER_ENABLED", "MAX_CLAIM_RETRIEVALS"):
            monkeypatch.delenv(var, raising=False)
        cfg = self._make_config()
        assert cfg.verification_enabled is True
        assert cfg.temporal_filter_enabled is True
        assert cfg.tier_caps("ollama")["max_claim_retrievals"] > 0

    def test_eval_arm_switches_env_off(self, monkeypatch) -> None:
        monkeypatch.setenv("VERIFICATION_ENABLED", "0")
        monkeypatch.setenv("TEMPORAL_FILTER_ENABLED", "0")
        monkeypatch.setenv("MAX_CLAIM_RETRIEVALS", "0")
        cfg = self._make_config()
        assert cfg.verification_enabled is False
        assert cfg.temporal_filter_enabled is False
        assert cfg.max_claim_retrievals == 0
        assert cfg.tier_caps("ollama")["max_claim_retrievals"] == 0
        snap = cfg.as_snapshot()
        assert snap["verification_enabled"] is False
        assert snap["temporal_filter_enabled"] is False


# ─── Settings tests ───────────────────────────────────────────────────────────


class TestSettings:
    """Tests for pydantic Settings validation."""

    def _make_settings(self, **overrides):
        """Create Settings with test values, bypassing .env file."""
        from app.config.settings import Settings

        base = {
            "jwt_secret": "a" * 64,
            "gemini_api_key": "test-key",
            "mongodb_uri": "mongodb://localhost:27017",
            "app_env": "development",
            "cors_origins": "http://localhost:5173",
        }
        base.update(overrides)
        # Override env_file to prevent loading actual .env
        with patch.dict(os.environ, base, clear=False):
            return Settings(**base)

    def test_valid_settings_construct(self) -> None:
        settings = self._make_settings()
        assert settings.app_env == "development"

    def test_cors_origins_list_parsed(self) -> None:
        settings = self._make_settings(cors_origins="http://localhost:5173,https://app.example.com")
        origins = settings.cors_origins_list
        assert len(origins) == 2
        assert "http://localhost:5173" in origins

    def test_short_jwt_secret_rejected(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="JWT_SECRET must be at least"):
            self._make_settings(jwt_secret="short")

    def test_invalid_app_env_rejected(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            self._make_settings(app_env="invalid")

    def test_invalid_log_level_rejected(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            self._make_settings(log_level="VERBOSE")

    def test_log_level_uppercased(self) -> None:
        settings = self._make_settings(log_level="info")
        assert settings.log_level == "INFO"

    def test_is_development(self) -> None:
        settings = self._make_settings(app_env="development")
        assert settings.is_development()
        assert not settings.is_production()

    def test_production_requires_qdrant_key(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError, match="QDRANT_API_KEY must be set in production"):
            self._make_settings(app_env="production", qdrant_api_key="")

    def test_production_rejects_env_example_jwt_placeholder(self) -> None:
        """The shipped template placeholder is 44 chars, so it clears the
        length check — production must reject it explicitly."""
        from pydantic import ValidationError

        placeholder = "REPLACE_WITH_LONG_RANDOM_SECRET_AT_LEAST_32_CHARS"
        assert len(placeholder) >= 32
        with pytest.raises(ValidationError, match="placeholder"):
            self._make_settings(app_env="production", qdrant_api_key="k", jwt_secret=placeholder)

    def test_production_accepts_real_jwt_secret(self) -> None:
        settings = self._make_settings(app_env="production", qdrant_api_key="k")
        assert settings.is_production()


class TestAnalysisModelPolicy:
    def test_known_local_model_override_is_allowed(self, monkeypatch) -> None:
        from app.api.v1.schemas.analysis import AnalysisCreate

        # Patch the discovery cache to include the expected model
        monkeypatch.setattr(
            "app.llm.local_llm.get_discovered_llms",
            lambda provider: (
                frozenset(["granite4.2:3b-q4_K_M"]) if provider == "ollama" else frozenset()
            ),
        )

        request = AnalysisCreate(
            knowledge_base_id="64ee39d09c6292376e191983",
            query="What changed?",
            llm_provider="ollama",
            llm_model="granite4.2:3b-q4_K_M",
        )
        assert request.llm_model == "granite4.2:3b-q4_K_M"

    def test_arbitrary_huggingface_llm_model_is_rejected(self) -> None:
        from pydantic import ValidationError

        from app.api.v1.schemas.analysis import AnalysisCreate

        with pytest.raises(ValidationError, match=r"No ollama models discovered|not enabled"):
            AnalysisCreate(
                knowledge_base_id="64ee39d09c6292376e191983",
                query="Load this model",
                llm_provider="ollama",
                llm_model="attacker/arbitrary-model",
            )

    def test_runtime_discovered_llamacpp_model_is_allowed(self, monkeypatch) -> None:
        """Models discovered from the running llama.cpp server must be selectable.

        Regression for: the /models dropdown lists live-discovered GGUFs, but the
        AnalysisCreate allowlist only accepted the static INSTALLED_LLAMACPP_LLMS,
        so newly-installed weights (e.g. SmolLM3-3B GGUF) were rejected on submit.
        """
        from app.api.v1.schemas.analysis import AnalysisCreate

        discovered = {"huggingface/SmolLM3-3B-GGUF:Q4_K_M"}
        monkeypatch.setattr(
            "app.llm.local_llm.get_discovered_llms",
            lambda provider: frozenset(discovered) if provider == "llama_cpp" else frozenset(),
        )

        request = AnalysisCreate(
            knowledge_base_id="64ee39d09c6292376e191983",
            query="Analyze using the freshly installed GGUF",
            llm_provider="llama_cpp",
            llm_model="huggingface/SmolLM3-3B-GGUF:Q4_K_M",
        )
        assert request.llm_model == "huggingface/SmolLM3-3B-GGUF:Q4_K_M"

    def test_runtime_discovered_mlx_model_is_allowed(self, monkeypatch) -> None:
        """MLX weights served by mlx_lm.server must be selectable per request."""
        from app.api.v1.schemas.analysis import AnalysisCreate

        discovered = {"mlx-community/LFM2.5-1.2B-Instruct-4bit"}
        monkeypatch.setattr(
            "app.llm.local_llm.get_discovered_llms",
            lambda provider: frozenset(discovered) if provider == "mlx" else frozenset(),
        )

        request = AnalysisCreate(
            knowledge_base_id="64ee39d09c6292376e191983",
            query="Analyze using the MLX model",
            llm_provider="mlx",
            llm_model="mlx-community/LFM2.5-1.2B-Instruct-4bit",
        )
        assert request.llm_model == "mlx-community/LFM2.5-1.2B-Instruct-4bit"

    def test_non_discovered_model_still_rejected_with_empty_caches(self) -> None:
        """Without discovery or static allowlist matches, requests stay rejected."""
        from pydantic import ValidationError

        from app.api.v1.schemas.analysis import AnalysisCreate

        with pytest.raises(ValidationError, match=r"No llama_cpp models discovered|not enabled"):
            AnalysisCreate(
                knowledge_base_id="64ee39d09c6292376e191983",
                query="This must stay blocked",
                llm_provider="llama_cpp",
                llm_model="attacker/arbitrary-model",
            )

    def test_current_gemini_model_is_allowed(self) -> None:
        """Cloud allowlists come from models.yaml, not a hardcoded set.

        Regression for: a newly shipped Gemini model (models.yaml +
        recent Gemini releases) was rejected with "Model is not enabled
        for provider 'gemini'" because the schema hardcoded the previous
        generation's model IDs.
        """
        from app.api.v1.schemas.analysis import AnalysisCreate
        from app.config import get_model_config

        current = get_model_config().llm_model_for("gemini")
        assert current in get_model_config().supported_gemini_models
        request = AnalysisCreate(
            knowledge_base_id="64ee39d09c6292376e191983",
            query="Describe the knowledge base and its contents",
            llm_provider="gemini",
            llm_model=current,
        )
        assert request.llm_model == current

    def test_unknown_gemini_model_still_rejected(self) -> None:
        """The yaml-driven allowlist must still block arbitrary cloud models."""
        from pydantic import ValidationError

        from app.api.v1.schemas.analysis import AnalysisCreate

        with pytest.raises(ValidationError, match="not enabled"):
            AnalysisCreate(
                knowledge_base_id="64ee39d09c6292376e191983",
                query="This must stay blocked",
                llm_provider="gemini",
                llm_model="gemini-99-ultra",
            )

    def test_merge_discovered_llms_filters_embedding_models(self) -> None:
        from app.llm.local_llm import get_discovered_llms, merge_discovered_llms

        merge_discovered_llms("ollama", ["granite4.2:3b-q4_K_M", "nomic-embed-text"])
        discovered = get_discovered_llms("ollama")
        assert "granite4.2:3b-q4_K_M" in discovered
        assert "nomic-embed-text" not in discovered

    def test_arbitrary_embedding_repository_is_rejected(self, monkeypatch) -> None:
        # No per-request embedding choice exists: attacker-controlled model IDs
        # in the payload are dropped (extra='ignore') and can never reach a
        # model loader. The engine always serves models.yaml `embedding.model`.
        import app.llm.local_llm as _llm_mod
        from app.api.v1.schemas.analysis import AnalysisCreate
        from app.config import get_model_config

        _orig_get_discovered = _llm_mod.get_discovered_llms
        _llm_mod.get_discovered_llms = lambda provider: frozenset(
            ["granite4.2:3b-q4_K_M", "gemma3:1b"]
            if provider == "ollama"
            else [
                "LiquidAI/LFM2.5-1.2B-Instruct-GGUF:Q4_K_M",
                "occ-ai/OCC-RAG-1.7B-GGUF:Q4_K_M",
                "ibm-granite/granite-4.2-3b-GGUF:Q4_K_M",
            ]
        )

        try:
            schema = AnalysisCreate(
                **{
                    "knowledge_base_id": "64ee39d09c6292376e191983",
                    "query": "Embed this",
                    "llm_provider": "ollama",
                    "llm_model": "granite4.2:3b-q4_K_M",
                    "embedding_provider": "huggingface",
                    "embedding_model": "attacker/untrusted-code",
                }
            )
            assert not hasattr(schema, "embedding_model")
            assert get_model_config().embedding_model == "BAAI/bge-small-en-v1.5"
        finally:
            _llm_mod.get_discovered_llms = _orig_get_discovered
