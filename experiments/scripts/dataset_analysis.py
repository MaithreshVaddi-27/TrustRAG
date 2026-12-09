#!/usr/bin/env python3
"""Schema/count analysis for datasets without a runnable proxy experiment (ALCE, TimeQA,
FreshQA, auxiliary NQ/HotpotQA/FEVER samples). Output: experiments/results/dataset-analysis.json"""
import collections, csv, json
from _common import DATA, save_json

def run_analyze():
    out = {}
    alce_dir = DATA / "alce" / "extracted" / "ALCE-data"
    if alce_dir.exists():
        files = {}
        for p in sorted(alce_dir.glob("*.json")):
            try:
                d = json.load(open(p)); rec = d[0] if isinstance(d, list) and d else {}
                files[p.name] = {"n": len(d) if isinstance(d, list) else None, "keys": list(rec.keys())[:12]}
            except Exception as e:
                files[p.name] = {"error": str(e)[:120]}
        out["ALCE"] = files
    tq = []
    for p in sorted((DATA / "timeqa").glob("*.json")):
        tq += [x["row"] for x in json.load(open(p)).get("rows", [])]
    if tq:
        out["TimeQA_hugosousa_sample"] = {"n": len(tq), "keys": list(tq[0].keys()),
            "level_counts": dict(collections.Counter(str(r.get("level")) for r in tq)),
            "n_hard": sum(1 for r in tq if str(r.get("level")).lower() == "hard")}
    fpath = DATA / "freshqa" / "freshqa_sheet1.csv"
    if fpath.exists():
        rows = list(csv.reader(open(fpath)))
        hdr_i = next(i for i, r in enumerate(rows) if r and r[0] == "id")
        hdr, data = rows[hdr_i], rows[hdr_i+1:]
        fi = hdr.index("fact_type") if "fact_type" in hdr else None
        out["FreshQA_sheet1"] = {"header_row": hdr_i, "columns": hdr, "n_rows": len(data),
            "fact_type_counts": dict(collections.Counter(r[fi] for r in data if len(r) > fi))}
    for name, p in [("NQ_open", DATA/"auxiliary"/"nq_open_validation_rows0-100.json"),
                    ("HotpotQA_lucadiliello", DATA/"auxiliary"/"hotpotqa_validation_rows0-100.json"),
                    ("FEVER_copenlu", DATA/"auxiliary"/"fever_train_rows0-100.json")]:
        if p.exists():
            rr = [x["row"] for x in json.load(open(p)).get("rows", [])]
            out[name] = {"n_sampled": len(rr), "keys": list(rr[0].keys()) if rr else []}
    save_json("dataset-analysis.json", out)
    return out

if __name__ == "__main__":
    run_analyze(); print("done: analyze")
