"""
CiteLatch — Local LLM provider: model discovery.

Runtime discovery of locally-installed generative models via CLI tools
(ollama list, llama-server --cache-list, MLX HF scan). Includes persistence
to/from a JSON snapshot file so later-started processes seed identically.
"""

from __future__ import annotations

import asyncio
import json
import re
from contextlib import suppress
from pathlib import Path

from app.llm.providers.capabilities import _is_embedding_model_name
from app.observability.logging import get_logger

logger = get_logger(__name__)

__all__ = [
    "_discovered_llms",
    "_discovered_llms_lock",
    "_discovery_snapshot_path",
    "_is_embedding_model_name",
    "discover_hf_hub_gguf_models",
    "discover_llamacpp_cache_models",
    "discover_mlx_cache_models",
    "discover_ollama_cli_models",
    "get_discovered_llms",
    "load_discovery_snapshot",
    "merge_discovered_llms",
    "save_discovery_snapshot",
    "seed_local_model_discovery",
]


# Lazy imports to avoid circular import with app.llm.local_llm
def _get_state():
    import app.llm.local_llm as m

    return m._DISCOVERED_LLMS, m._DISCOVERED_LLMS_LOCK, m._DISCOVERY_SNAPSHOT_PATH


# Backward-compat accessors for the discovery state owned by app.llm.local_llm
def _discovered_llms():
    return _get_state()[0]


def _discovered_llms_lock():
    return _get_state()[1]


def _discovery_snapshot_path():
    return _get_state()[2]


def merge_discovered_llms(provider: str, models: list[str], replace: bool = False) -> None:
    """Cache live-discovered GENERATIVE model ids for a local provider.

    With ``replace=True`` the bucket is replaced by the fresh authoritative
    list (used when live CLI/API discovery succeeded) so uninstalled models
    stop being offered. An empty fresh list never wipes the cache — a
    transient discovery failure must not break in-flight request validation.
    """
    discovered_llms, discovered_llms_lock, _ = _get_state()
    clean = [m for m in models if m and not _is_embedding_model_name(m)]
    if not clean:
        return
    with discovered_llms_lock:
        if replace:
            discovered_llms[provider] = set(clean)
        else:
            bucket = discovered_llms.setdefault(provider, set())
            bucket.update(clean)


def get_discovered_llms(provider: str) -> frozenset[str]:
    """Return cached live-discovered model ids for a provider (empty if unknown)."""
    discovered_llms, discovered_llms_lock, _ = _get_state()
    with discovered_llms_lock:
        return frozenset(discovered_llms.get(provider, set()))


def save_discovery_snapshot() -> None:
    """Persist the current discovered-model cache for later processes."""
    discovered_llms, discovered_llms_lock, discovery_snapshot_path = _get_state()
    with discovered_llms_lock:
        payload = {
            "providers": {provider: sorted(models) for provider, models in discovered_llms.items()},
        }
    try:
        discovery_snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = discovery_snapshot_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp_path.replace(discovery_snapshot_path)
        logger.debug("Persisted model discovery snapshot", path=str(discovery_snapshot_path))
    except Exception as exc:
        logger.debug("Failed to persist model discovery snapshot", error=str(exc))


def load_discovery_snapshot() -> None:
    """Seed the in-process discovery cache from a previously-persisted snapshot."""
    _, _, discovery_snapshot_path = _get_state()
    try:
        data = json.loads(discovery_snapshot_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return
    except Exception:
        logger.debug("Failed to load model discovery snapshot", exc_info=True)
        return
    providers = data.get("providers", {}) if isinstance(data, dict) else {}
    for provider, models in providers.items():
        if isinstance(models, list):
            merge_discovered_llms(str(provider), [str(m) for m in models])


async def discover_ollama_cli_models() -> list[str] | None:
    """Run 'ollama list' CLI and return installed GENERATIVE model names only.

    Returns None when discovery FAILED (CLI missing/timeout/nonzero exit) —
    distinct from a successful empty listing — so callers can avoid
    evicting the known-model allowlist on a transient failure.
    """
    llm_models: list[str] = []
    try:
        proc = await asyncio.create_subprocess_exec(
            "ollama",
            "list",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=4.0)
        except TimeoutError:
            with suppress(Exception):
                proc.kill()
                await proc.wait()
            raise
        if proc.returncode == 0:
            lines = stdout.decode().strip().split("\n")
            for line in lines[1:]:
                parts = line.split()
                if parts and not _is_embedding_model_name(parts[0]):
                    llm_models.append(parts[0])
            return llm_models
    except Exception:
        logger.debug("Failed to run 'ollama list' CLI", exc_info=True)
    return None


async def discover_llamacpp_cache_models() -> list[str] | None:
    """Run 'llama-server --cache-list' CLI and return cached GENERATIVE model IDs only.

    Returns None when discovery FAILED (see discover_ollama_cli_models).
    """
    cache_models: list[str] = []
    try:
        proc = await asyncio.create_subprocess_exec(
            "llama-server",
            "--cache-list",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=4.0)
        except TimeoutError:
            with suppress(Exception):
                proc.kill()
                await proc.wait()
            raise
        if proc.returncode == 0:
            lines = stdout.decode().strip().split("\n")
            for line in lines:
                match = re.search(r"^\s*\d+\.\s*(.+)$", line)
                if match:
                    name = match.group(1).strip()
                    if not _is_embedding_model_name(name):
                        cache_models.append(name)
            return cache_models
    except Exception:
        logger.debug("Failed to run 'llama-server --cache-list' CLI", exc_info=True)
    return None


def discover_mlx_cache_models() -> list[str]:
    """Scan the local HuggingFace cache for downloaded MLX weights.

    MLX models ship as `.safetensors` (not GGUF), so the GGUF scan misses
    them. Matches `mlx-community` builds and any repo id containing `mlx`
    (case-insensitive); embedding models are filtered out by callers.
    Apple Silicon only — elsewhere the cache simply won't contain any.
    """
    mlx_models: list[str] = []
    hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
    if hf_cache.exists():
        for model_dir in hf_cache.glob("models--*"):
            dir_name = model_dir.name.replace("models--", "").replace("--", "/")
            if "mlx" in dir_name.lower() and "gguf" not in dir_name.lower():
                mlx_models.append(dir_name)
    return sorted(set(mlx_models))


def discover_hf_hub_gguf_models() -> list[str]:
    """Scan local HuggingFace cache for any downloaded GGUF blobs or models."""
    gguf_models: list[str] = []
    hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
    if hf_cache.exists():
        for model_dir in hf_cache.glob("models--*"):
            dir_name = model_dir.name.replace("models--", "").replace("--", "/")
            if "gguf" in dir_name.lower():
                gguf_models.append(dir_name)
    return gguf_models


async def seed_local_model_discovery(
    *, served_llamacpp: list[str] | None = None
) -> dict[str, list[str]]:
    """Discover locally-installed GENERATIVE models and warm the shared cache."""
    load_discovery_snapshot()

    # Import lazily so test monkeypatches on app.llm.local_llm take effect
    import app.llm.local_llm as _llm_mod

    # None = discovery FAILED (CLI missing/timeout): keep the warmed
    # snapshot cache untouched. A successful listing REPLACES the bucket so
    # uninstalled models are evicted instead of lingering in the allowlist.
    ollama_raw = await _llm_mod.discover_ollama_cli_models()
    llamacpp_raw = served_llamacpp or await _llm_mod.discover_llamacpp_cache_models()
    mlx_models = [
        m for m in _llm_mod.discover_mlx_cache_models() if not _is_embedding_model_name(m)
    ]

    ollama_models: list[str] = []
    if ollama_raw is not None:
        ollama_models = [m for m in ollama_raw if not _is_embedding_model_name(m)]
        merge_discovered_llms("ollama", ollama_models, replace=True)
    llamacpp_models: list[str] = []
    if llamacpp_raw is not None:
        llamacpp_models = [m for m in llamacpp_raw if not _is_embedding_model_name(m)]
        merge_discovered_llms("llama_cpp", llamacpp_models, replace=True)
    # MLX cache scan is a plain filesystem walk — always authoritative.
    merge_discovered_llms("mlx", mlx_models, replace=True)
    save_discovery_snapshot()

    return {"ollama": ollama_models, "llama_cpp": llamacpp_models, "mlx": mlx_models}
