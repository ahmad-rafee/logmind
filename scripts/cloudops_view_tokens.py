"""Measure token size of the cloudops_view PromptInput (JSON form) per Boutique case.

Counts view tokens only (no system prompt/chat template), Qwen3-1.7B pinned tokenizer.
Development splits only.
"""

import argparse
import collections
import json
import statistics
from pathlib import Path

from logmind.cloudops_split import DEV_STRATA, Assignment, verify_pin
from logmind.cloudops_view import build_view

BUDGETS = (4096, 8192, 16384, 32768)


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(q * len(values)))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--revision", required=True, help="pinned tokenizer snapshot revision")
    parser.add_argument("--strata", nargs="+", default=list(DEV_STRATA), choices=list(DEV_STRATA))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(
        "Qwen/Qwen3-1.7B", revision=args.revision, local_files_only=True
    )
    verify_pin(args.repo)
    assignment = Assignment.load(args.assignment)
    systems = assignment.systems
    totals, comp = (
        collections.defaultdict(list),
        collections.defaultdict(lambda: collections.defaultdict(list)),
    )
    rows = []
    for meta in sorted((args.repo / "benchmark").glob("*/*/*/metadata.json")):
        if meta.relative_to(args.repo / "benchmark").parts[0] not in systems:
            continue
        res = json.loads(meta.read_bytes())["result"]
        stratum = assignment.stratum(
            str(meta.parent.relative_to(args.repo / "benchmark")),
            res["root_cause"],
            res["fault_object"],
        )
        if stratum not in args.strata:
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
        rows.append(
            {
                "case": str(meta.parent.relative_to(args.repo / "benchmark")),
                "stratum": stratum,
                "category": res["fault_taxonomy"],
                "tokens": total,
                "parts": counts,
            }
        )
    allv = [r["tokens"] for r in rows]
    print(
        f"cases={len(rows)} median={statistics.median(allv):.0f} p90={pct(allv, 0.9)} max={max(allv)}"
    )
    for b in BUDGETS:
        print(f"  fit<= {b:5d}: {sum(v <= b for v in allv) / len(allv):.3f}")
    for key in sorted(totals):
        v = totals[key]
        med = {k: statistics.median(x) for k, x in comp[key].items()}
        print(
            f"  {key[0]:22s}/{key[1]:11s} n={len(v):3d} median={statistics.median(v):6.0f} max={max(v):6d} "
            + " ".join(f"{k}={m:.0f}" for k, m in med.items())
        )
    if args.output:
        args.output.write_text(
            json.dumps({"revision": args.revision, "rows": rows}, indent=1) + "\n"
        )


if __name__ == "__main__":
    main()
