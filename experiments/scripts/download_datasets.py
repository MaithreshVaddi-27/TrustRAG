#!/usr/bin/env python3
"""Download sampled rows for checklist benchmarks via HF datasets-server rows API.

Pre-registered sampling (documented in experiments/README.md):
- RAGBench: configs covidqa/hotpotqa/msmarco/expertqa, splits validation+test, first 100 rows each.
- TimeQA (hugosousa/TimeQA): test split, offsets 0..400 step 100 (500 rows; 'hard' subset selected at analysis).
- NQ-open: validation first 100. HotpotQA (lucadiliello): validation first 100.
- FEVER (copenlu/fever_gold_evidence mirror): train first 100.
Raw server JSON is preserved verbatim. Re-running overwrites samples deterministically.
"""
import json, pathlib, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data"

def fetch(url: str, dest: pathlib.Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as r:
        data = r.read()
    dest.write_bytes(data)
    return len(data)

def rows(dataset, config, split, offset, length, dest):
    url = (f"https://datasets-server.huggingface.co/rows?dataset={dataset}"
           f"&config={config}&split={split}&offset={offset}&length={length}")
    n = fetch(url, dest)
    print(f"{dest.relative_to(ROOT)}  {n} bytes  <- {dataset}/{config}/{split}@{offset}+{length}")

manifest = []

# RAGBench
for cfg in ["covidqa", "hotpotqa", "msmarco", "expertqa"]:
    for split in ["validation", "test"]:
        p = OUT / "ragbench" / f"{cfg}_{split}_rows0-100.json"
        rows("galileo-ai/ragbench", cfg, split, 0, 100, p); manifest.append(str(p.relative_to(ROOT)))

# TimeQA test sample (500 rows in 5 pages of 100)
for off in range(0, 500, 100):
    p = OUT / "timeqa" / f"test_rows{off}-{off+100}.json"
    rows("hugosousa/TimeQA", "default", "test", off, 100, p); manifest.append(str(p.relative_to(ROOT)))

# Auxiliary samples
for ds, cfg, split, name in [
    ("google-research-datasets/nq_open", "nq_open", "validation", "nq_open_validation_rows0-100.json"),
    ("lucadiliello/hotpotqa", "default", "validation", "hotpotqa_validation_rows0-100.json"),
    ("copenlu/fever_gold_evidence", "default", "train", "fever_train_rows0-100.json"),
]:
    p = OUT / "auxiliary" / name
    rows(ds, cfg, split, 0, 100, p); manifest.append(str(p.relative_to(ROOT)))

print("\nDone:", len(manifest), "files")
