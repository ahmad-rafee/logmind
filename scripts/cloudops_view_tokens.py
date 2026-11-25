"""Measure token size of the cloudops_view PromptInput (JSON form) per Boutique case.

Counts view tokens only (no system prompt/chat template), Qwen3-1.7B pinned tokenizer.
Development splits only.
"""

import argparse
import collections
import json
import statistics
from pathlib import Path

from logmind.cloudops_view import build_view

BUDGETS = (4096, 8192, 16384, 32768)


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(q * len(values)))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--assignment", type=Path, default=Path("data/cloudops/split_assignment.json"))
    parser.add_argument("--revision", required=True, help="pinned tokenizer snapshot revision")
    parser.add_argument("--splits", nargs="+", default=["train", "val"], choices=["train", "val"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained("Qwen/Qwen3-1.7B", revision=args.revision, local_files_only=True)
    loaded = json.loads(args.assignment.read_bytes())
    systems = loaded["systems"]
    info = {t: i for c in loaded["assignment"].values() for t, i in c.items()}
    totals, comp = collections.defaultdict(list), collections.defaultdict(lambda: collections.defaultdict(list))
    rows = []
    for meta in sorted((args.repo / "benchmark").glob("*/*/*/metadata.json")):
        if meta.relative_to(args.repo / "benchmark").parts[0] not in systems:
            continue
        res = json.loads(meta.read_bytes())["result"]
        i = info[res["root_cause"]]
        if i["tier"] != "A" or i["split"] not in args.splits:
            continue
        view = build_view(meta.parent, str(meta.parent.relative_to(args.repo / "benchmark")))
        counts = {"json": len(tok.encode(json.dumps(view.model_dump(), ensure_ascii=False)))}
        total = sum(counts.values())
        key = (res["fault_taxonomy"], meta.parts[-4])
        totals[key].append(total)
        for k, n in counts.items():
            comp[key][k].append(n)
        if max(counts.values()) > 20000:
            print("  LARGE", meta.parent.relative_to(args.repo / "benchmark"), counts)
        rows.append({"case": str(meta.parent.relative_to(args.repo / "benchmark")),
                     "split": i["split"], "category": res["fault_taxonomy"], "tokens": total, "parts": counts})
    allv = [r["tokens"] for r in rows]
    print(f"cases={len(rows)} median={statistics.median(allv):.0f} p90={pct(allv, .9)} max={max(allv)}")
    for b in BUDGETS:
        print(f"  fit<= {b:5d}: {sum(v <= b for v in allv) / len(allv):.3f}")
    for key in sorted(totals):
        v = totals[key]
        med = {k: statistics.median(x) for k, x in comp[key].items()}
        print(f"  {key[0]:22s}/{key[1]:11s} n={len(v):3d} median={statistics.median(v):6.0f} max={max(v):6d} "
              + " ".join(f"{k}={m:.0f}" for k, m in med.items()))
    if args.output:
        args.output.write_text(json.dumps({"revision": args.revision, "rows": rows}, indent=1) + "\n")


if __name__ == "__main__":
    main()
