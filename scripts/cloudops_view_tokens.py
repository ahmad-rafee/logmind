"""Measure token size of the draft namespace-wide view per Cloud-OpsBench case (D3 consequence).

Draft view components, none using gold labels:
  pods     `kubectl get pods -n <ns>`
  events   `kubectl get events -n <ns>`
  alerts   alert.json
  describe `kubectl describe pods <pod>` for up to MAX_DESCRIBE abnormal pods
  errlogs  cached GetErrorLogs summaries, non-empty, top MAX_LOGS services by error count
Counts view tokens only (no system prompt/chat template). Development splits only.
"""

import argparse
import collections
import json
import statistics
from pathlib import Path

MAX_DESCRIBE = 5
MAX_LOGS = 5
BUDGETS = (4096, 8192, 16384, 32768)


def _loads(text):
    try:
        return json.loads(text)
    except ValueError:
        return None


def build_view(case_dir: Path):
    raw = case_dir / "raw_data"
    states = json.loads((raw / "k8s_states.json").read_bytes())
    ns = next(k for k in states if k.startswith("kubectl get pods -n ")).split()[4]
    pods = states.get(f"kubectl get pods -n {ns}", "")
    parts = {"pods": pods, "events": states.get(f"kubectl get events -n {ns}", "")}
    alerts = json.loads((raw / "alert.json").read_bytes())
    parts["alerts"] = json.dumps(alerts, indent=1) if alerts else ""
    scored = []
    for line in pods.splitlines()[1:]:
        f = line.split()
        if len(f) >= 4:
            a, _, b = f[1].partition("/")
            score = 3 * (f[2] != "Running" or a != b) + 2 * (f[3].isdigit() and int(f[3]) > 0)
            if score:
                scored.append((-score, f[0]))
    abnormal = [name for _, name in sorted(scored)]
    parts["describe"] = "\n\n".join(
        states.get(f"kubectl describe pods {p} -n {ns}", "") for p in abnormal[:MAX_DESCRIBE]
    )
    cache = json.loads((case_dir / "tool_cache.json").read_bytes())
    logs = []
    for key, value in cache.items():
        if not key.startswith("GetErrorLogs:") or not value:
            continue
        data = value if isinstance(value, dict) else _loads(value)
        text = value if isinstance(value, str) else json.dumps(value, indent=1)
        logs.append(((data or {}).get("total_errors", 0), key, text))
    logs.sort(key=lambda x: (-x[0], x[1]))
    parts["errlogs"] = "\n\n".join(v for _, _, v in logs[:MAX_LOGS])
    return parts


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
        parts = build_view(meta.parent)
        counts = {k: len(tok.encode(v)) if v else 0 for k, v in parts.items()}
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
