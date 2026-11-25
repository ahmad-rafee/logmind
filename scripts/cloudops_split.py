"""Deterministic root-cause-grouped split of Cloud-OpsBench (see experiments/METHODOLOGY_V2_PROTOCOL.md).

Reads only metadata.json label fields; no model output or evidence text is consulted,
so the assignment cannot be tuned on results.
"""

import argparse
import collections
import json
import random
from pathlib import Path

MIN_HELDOUT_CASES = 8  # types with fewer cases always stay in train
HELDOUT_CAP = 20  # held-out types are subsampled to at most this many cases (applied at load time)
TIER_A = {
    "Admission_Fault",
    "Scheduling_Fault",
    "Startup_Fault",
    "Runtime_Fault",
    "Service_Routing_Fault",
}


def collect(benchmark: Path, systems):
    counts = collections.defaultdict(collections.Counter)
    for path in sorted(benchmark.glob("*/*/*/metadata.json")):
        if path.relative_to(benchmark).parts[0] not in systems:
            continue
        result = json.loads(path.read_bytes())["result"]
        counts[result["fault_taxonomy"]][result["root_cause"]] += 1
    return counts


def assign(counts, seed: int):
    rng = random.Random(seed)
    split = {}
    for category in sorted(counts):
        types = sorted(counts[category])
        eligible = [t for t in types if counts[category][t] >= MIN_HELDOUT_CASES]
        rng.shuffle(eligible)
        k = 2 if len(types) >= 12 else 1
        if len(eligible) < 2 * k:
            k = len(eligible) // 2
        for i, t in enumerate(eligible):
            split[t] = "val" if i < k else "test" if i < 2 * k else "train"
        for t in types:
            split.setdefault(t, "train")
    return split


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, required=True, help="Cloud-OpsBench benchmark/ directory")
    parser.add_argument("--seed", type=int, default=20261125)
    parser.add_argument("--systems", nargs="+", default=["boutique"], choices=["boutique", "trainticket"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    counts = collect(args.benchmark, args.systems)
    split = assign(counts, args.seed)
    table = {
        category: {
            t: {"cases": n, "split": split[t], "tier": "A" if category in TIER_A else "B"}
            for t, n in sorted(types.items())
        }
        for category, types in sorted(counts.items())
    }
    totals = collections.defaultdict(collections.Counter)
    for category, types in table.items():
        for info in types.values():
            n = info["cases"] if info["split"] == "train" else min(info["cases"], HELDOUT_CAP)
            totals[info["split"]][category] += n
    out = {"seed": args.seed, "systems": sorted(args.systems), "min_heldout_cases": MIN_HELDOUT_CASES, "heldout_cap": HELDOUT_CAP,
           "assignment": table, "case_totals": {s: dict(c) for s, c in totals.items()}}
    text = json.dumps(out, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text)
    for s in ("train", "val", "test"):
        a = sum(v for c, v in totals[s].items() if c in TIER_A)
        print(f"{s}: tierA={a} all={sum(totals[s].values())}", dict(totals[s]))
    for category, types in table.items():
        held = {s: [t for t, i in types.items() if i["split"] == s] for s in ("val", "test")}
        print(category, "val:", held["val"], "test:", held["test"])


if __name__ == "__main__":
    main()
