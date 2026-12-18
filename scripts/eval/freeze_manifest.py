#!/usr/bin/env python3
"""
CiteLatch Gate 6 Reproducibility Artifact Freeze.

Captures a deterministic snapshot of the repository revision, runtime config
digests, decoding settings, and local ONNX weight hashes so benchmark outputs
can be tied to an exact build and artifact state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent


def sha256_file(path: Path) -> str:
    """Return the lowercase SHA-256 hex digest of a file (chunked read)."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _git_output(repo_root: Path, *args: str) -> str | None:
    git_bin = shutil.which("git")
    if not git_bin:
        return None
    try:
        res = subprocess.run(  # noqa: S603 - fixed git executable with constant query args
            [git_bin, *args],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
        return res.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _file_record(path: Path, *, base_dir: Path | None = None) -> dict[str, Any]:
    label = str(path.relative_to(base_dir)) if base_dir else str(path)
    if not path.is_file():
        return {"path": label, "present": False, "sha256": None, "bytes": None}
    return {
        "path": label,
        "present": True,
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
    }


def _load_models_summary(models_yaml: Path) -> dict[str, Any]:
    if not models_yaml.is_file():
        return {}
    try:
        import yaml

        data = yaml.safe_load(models_yaml.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}
    runtime = data.get("runtime") or {}
    llm = data.get("llm") or {}
    embedding = data.get("embedding") or {}
    return {
        "config_version": runtime.get("config_version"),
        "model_mlx": llm.get("model_mlx"),
        "llm_provider": llm.get("provider"),
        "llm_temperature": llm.get("temperature"),
        "llm_top_p": llm.get("top_p"),
        "llm_max_output_tokens": llm.get("max_output_tokens"),
        "embedding_model": embedding.get("model"),
        "embedding_dimensionality": embedding.get("output_dimensionality"),
        "embedding_version": embedding.get("version"),
    }


def mlx_snapshot(model: str) -> Path:
    """Resolve the cached revision locally. Never download weights during a freeze."""
    home = Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface"))
    hub = Path(os.environ.get("HF_HUB_CACHE", home / "hub"))
    repo = hub / ("models--" + model.replace("/", "--"))
    revision = (repo / "refs/main").read_text().strip()
    return repo / "snapshots" / revision


def generator_files(path: Path) -> list[dict[str, Any]]:
    """Hash a standalone local weight or the complete sharded MLX snapshot."""
    if path.is_file():
        return [_file_record(path, base_dir=path.parent)]
    index = path / "model.safetensors.index.json"
    files = sorted(path.glob("*.safetensors"))
    if not files:
        raise FileNotFoundError(f"No generator weights in {path}")
    if index.is_file():
        shards = set(json.loads(index.read_text())["weight_map"].values())
        if not shards or not shards.issubset({f.name for f in files}):
            raise ValueError("Incomplete generator shard set")
    return [_file_record(f, base_dir=path) for f in files + sorted(path.glob("*.json"))]


def build_manifest(
    repo_root: Path = ROOT,
    *,
    model_cache_dir: Path | None = None,
    seed: int = 42,
    generator_weights: Path | None = None,
) -> dict[str, Any]:
    """Assemble the Gate 6 reproducibility manifest dictionary."""
    cache_dir = model_cache_dir or (repo_root / "apps" / "api" / ".model_cache")
    onnx_names = [
        "bge-small-en-v1.5.onnx",
        "reranker-ms-marco-MiniLM-L-6-v2_int8.onnx",
    ]
    base = repo_root if cache_dir.is_relative_to(repo_root) else None
    onnx_weights = [_file_record(cache_dir / name, base_dir=base) for name in onnx_names]

    git_commit = _git_output(repo_root, "rev-parse", "HEAD")
    git_branch = _git_output(repo_root, "rev-parse", "--abbrev-ref", "HEAD")
    git_status = _git_output(repo_root, "status", "--porcelain")

    models_yaml = repo_root / "apps" / "api" / "config" / "models.yaml"
    ports_yaml = repo_root / "config" / "ports.yaml"
    qdrant_init = repo_root / "apps" / "api" / "app" / "persistence" / "qdrant" / "__init__.py"
    models_summary = _load_models_summary(models_yaml)

    # E0: pin prompt templates — git commit covers them implicitly, but an
    # experiment record must name the exact prompt bytes it ran.
    prompt_files = [
        repo_root / "apps" / "api" / "app" / "rag" / "generation" / "prompt.py",
        repo_root / "apps" / "api" / "app" / "rag" / "verification" / "prompts.py",
    ]
    prompts = [_file_record(p, base_dir=repo_root) for p in prompt_files]

    return {
        "manifest_version": "1.0",
        "seed": seed,
        "harness": {
            str(p.relative_to(repo_root)): sha256_file(p)
            for directory in ("experiments/scripts", "scripts/eval", "apps/api/tests/eval")
            for p in sorted((repo_root / directory).glob("*"))
            if p.suffix in {".py", ".sh"} and p.is_file()
        },
        "generator_weights": generator_files(generator_weights) if generator_weights else [],
        "generator_revision": (
            generator_weights.name
            if generator_weights and generator_weights.parent.name == "snapshots"
            else None
        ),
        "generated_at": datetime.now(UTC).isoformat(),
        "git": {
            "commit": git_commit,
            "branch": git_branch,
            "dirty": bool(git_status) if git_status is not None else None,
        },
        "environment": {
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "configs": {
            "models_yaml": _file_record(models_yaml, base_dir=repo_root),
            "ports_yaml": _file_record(ports_yaml, base_dir=repo_root),
            "summary": models_summary,
        },
        "qdrant_schema": {
            "schema_source": _file_record(qdrant_init, base_dir=repo_root),
            "dense_vector_dim": models_summary.get("embedding_dimensionality"),
            "dense_distance": "COSINE",
            "sparse_vector_name": "sparse-text",
            "sparse_modifier": "IDF",
        },
        "onnx_weights": onnx_weights,
        "prompts": prompts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional output path for the manifest JSON (defaults to stdout).",
    )
    parser.add_argument("--seed", type=int, default=42, help="Sampling seed, not model RNG")
    parser.add_argument("--generator-weights", type=Path, help="Local weight file or MLX snapshot")
    args = parser.parse_args(argv)

    manifest = build_manifest(ROOT, seed=args.seed, generator_weights=args.generator_weights)
    payload = json.dumps(manifest, indent=2) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as out:
            out.write(payload)
        print(f"Wrote {args.out}")
    else:
        sys.stdout.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
