"""D3 measurement: can a gold-free rule select the failing object? (see experiments/METHODOLOGY_V2_PROTOCOL.md)

The selector sees only pod status, alerts and logs; gold fault_object is used only to score recall.
Develop on --split train; check on val; test is run once after the selector is frozen.
"""

import argparse
import collections
import json
import re
from pathlib import Path

from logmind.cloudops_split import Assignment, verify_pin

ERRORISH = re.compile(r"error|exception|fail|refused|timeout|unavailable|denied", re.I)
POD_RS = re.compile(r"^(.*)-[a-z0-9]{8,10}-[a-z0-9]{5}$")
POD_STS = re.compile(r"^(.*)-\d+$")


def app_of(pod: str) -> str:
    for rx in (POD_RS, POD_STS):
        m = rx.match(pod)
        if m:
            return m.group(1)
    return pod


def select(case_dir: Path, k: int = 3):
    raw = case_dir / "raw_data"
    states = json.loads((raw / "k8s_states.json").read_bytes())
    pods_text = next(
        (
            v
            for key, v in states.items()
            if key.startswith("kubectl get pods") and " -o" not in key and " -l" not in key
        ),
        "",
    )
    score = collections.Counter()
    abnormal_pods = 0
    for line in pods_text.splitlines()[1:]:
        f = line.split()
        if len(f) < 4:
            continue
        name, ready, status = f[0], f[1], f[2]
        app = app_of(name)
        a, _, b = ready.partition("/")
        bad = status != "Running" or a != b
        restarts = f[3].isdigit() and int(f[3]) > 0
        if bad:
            score[app] += 3
            abnormal_pods += 1
        if restarts:
            score[app] += 2
    alerts = json.loads((raw / "alert.json").read_bytes())
    for alert in alerts.get("alerts", []) if isinstance(alerts, dict) else []:
        score[app_of(alert.get("name", ""))] += 2
    logs = json.loads((raw / "logs.json").read_bytes())
    errors = collections.Counter()
    for svc, lines in logs.items():
        n = sum(1 for line in lines if ERRORISH.search(line))
        if n:
            score[svc] += 1
            errors[svc] = n
    if abnormal_pods == 0 and not alerts:
        score["namespace"] += 1.5
    ranked = sorted(score, key=lambda a: (-score[a], -errors[a], a))
    return ranked[:k]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument(
        "--split",
        choices=["train", "val"],
        required=True,
        help="dev strata only; val = U-val + S-val",
    )
    parser.add_argument("--show-misses", type=int, default=0)
    args = parser.parse_args()
    verify_pin(args.repo)
    assignment = Assignment.load(args.assignment)
    systems = assignment.systems
    wanted = {"train": {"train"}, "val": {"U-val", "S-val"}}[args.split]
    hits = collections.defaultdict(lambda: [0, 0, 0])  # n, @1, @3
    misses = []
    for meta in sorted((args.repo / "benchmark").glob("*/*/*/metadata.json")):
        if meta.relative_to(args.repo / "benchmark").parts[0] not in systems:
            continue
        res = json.loads(meta.read_bytes())["result"]
        if (
            assignment.stratum(
                str(meta.parent.relative_to(args.repo / "benchmark")),
                res["root_cause"],
                res["fault_object"],
            )
            not in wanted
            or assignment.tier(res["root_cause"]) != "A"
        ):
            continue
        gold_kind, _, gold_name = res["fault_object"].partition("/")
        gold = "namespace" if gold_kind == "namespace" else gold_name
        cand = select(meta.parent)
        h = hits[res["fault_taxonomy"]]
        h[0] += 1
        h[1] += bool(cand) and cand[0] == gold
        h[2] += gold in cand
        if gold not in cand:
            misses.append(
                (
                    str(meta.parent.relative_to(args.repo / "benchmark")),
                    res["root_cause"],
                    gold,
                    cand,
                )
            )
    n = sum(v[0] for v in hits.values())
    print(f"split={args.split} (Tier A) n={n}")
    for cat, (c, r1, r3) in sorted(hits.items()):
        print(f"  {cat:24s} n={c:3d} recall@1={r1 / c:.2f} recall@3={r3 / c:.2f}")
    print(
        f"  ALL                      n={n:3d} recall@1={sum(v[1] for v in hits.values()) / n:.3f} "
        f"recall@3={sum(v[2] for v in hits.values()) / n:.3f}"
    )
    for m in misses[: args.show_misses]:
        print("  miss:", m)


if __name__ == "__main__":
    main()
