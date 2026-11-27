"""Audit how well the failing pod's STATUS alone separates Cloud-OpsBench categories.

Uses the gold fault_object only to locate the pod (an audit aid, not an inference path).
Output informs abstention construction in experiments/METHODOLOGY_V2_PROTOCOL.md (D4).
"""

import argparse
import collections
import json
from pathlib import Path

TIER_A = {
    "Admission_Fault",
    "Scheduling_Fault",
    "Startup_Fault",
    "Runtime_Fault",
    "Service_Routing_Fault",
}


def failing_pod_status(case_dir: Path, app: str) -> str:
    states = json.loads((case_dir / "raw_data" / "k8s_states.json").read_bytes())
    text = next(
        (
            v
            for k, v in states.items()
            if k.startswith("kubectl get pods") and " -o" not in k and " -l" not in k
        ),
        "",
    )
    rows = [line.split() for line in text.splitlines()[1:] if line.startswith(app)]
    return rows[0][2] if rows and len(rows[0]) > 2 else "NA"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Cloud-OpsBench checkout")
    parser.add_argument("--systems", nargs="+", default=["boutique"])
    parser.add_argument("--tier-a-only", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    status = collections.defaultdict(collections.Counter)
    milestones = collections.Counter()
    for path in sorted((args.repo / "process-label").glob("*/*/*/milestone.json")):
        label = json.loads(path.read_bytes())
        category = label["result"]["fault_taxonomy"]
        if path.relative_to(args.repo / "process-label").parts[0] not in args.systems:
            continue
        if args.tier_a_only and category not in TIER_A:
            continue
        milestones[len(label["milestones"])] += 1
        case_dir = args.repo / "benchmark" / path.relative_to(args.repo / "process-label").parent
        app = label["result"]["fault_object"].split("/")[-1]
        status[failing_pod_status(case_dir, app)][category] += 1
    out = {
        "milestone_counts": dict(sorted(milestones.items())),
        "status_to_category": {s: dict(c) for s, c in sorted(status.items())},
    }
    text = json.dumps(out, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text)
    for s, c in sorted(status.items(), key=lambda x: -sum(x[1].values())):
        print(f"{s:28s} n={sum(c.values()):3d} {dict(c)}")


if __name__ == "__main__":
    main()
