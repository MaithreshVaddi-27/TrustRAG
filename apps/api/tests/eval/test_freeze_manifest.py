"""Unit tests for scripts/eval/freeze_manifest.py."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "eval" / "freeze_manifest.py"
spec = importlib.util.spec_from_file_location("freeze_manifest", SCRIPT)
assert spec and spec.loader
freeze_manifest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(freeze_manifest)


def test_build_manifest_hashes_present_and_missing_weights(tmp_path: Path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    bge = cache_dir / "bge-small-en-v1.5.onnx"
    bge.write_bytes(b"onnx-bge-fixture")

    repo_root = Path(__file__).resolve().parents[4]
    manifest = freeze_manifest.build_manifest(repo_root, model_cache_dir=cache_dir)

    assert manifest["manifest_version"] == "1.0"
    assert manifest["configs"]["models_yaml"]["present"] is True
    assert manifest["configs"]["models_yaml"]["sha256"]
    assert manifest["configs"]["summary"]["config_version"]
    assert manifest["configs"]["summary"]["embedding_model"] == "BAAI/bge-small-en-v1.5"

    weights = {w["path"].split("/")[-1]: w for w in manifest["onnx_weights"]}
    assert weights["bge-small-en-v1.5.onnx"]["present"] is True
    expected_sha = hashlib.sha256(b"onnx-bge-fixture").hexdigest()
    assert weights["bge-small-en-v1.5.onnx"]["sha256"] == expected_sha
    assert weights["reranker-ms-marco-MiniLM-L-6-v2_int8.onnx"]["present"] is False
    assert weights["reranker-ms-marco-MiniLM-L-6-v2_int8.onnx"]["sha256"] is None


def test_cli_writes_valid_json_file(tmp_path: Path):
    out_file = tmp_path / "manifest.json"
    exit_code = freeze_manifest.main(["--out", str(out_file)])
    assert exit_code == 0
    parsed = json.loads(out_file.read_text(encoding="utf-8"))
    assert parsed["git"]["commit"]
    assert len(parsed["onnx_weights"]) == 2
