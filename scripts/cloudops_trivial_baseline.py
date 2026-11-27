"""Trivial baseline over build_view output: how easy is the coarse category label?

Uses only pod-* and deployments-* observations (no labels, no events/logs). If this scores high,
the coarse headline recreates the v1 "too easy" artifact. Development splits only.
"""

import argparse
import collections
import json
from pathlib import Path

from logmind.cloudops_split import DEV_STRATA, Assignment, verify_pin
from logmind.cloudops_view import build_view

TIER_A = [
    "Admission_Fault",
    "Runtime_Fault",
    "Scheduling_Fault",
    "Service_Routing_Fault",
    "Startup_Fault",
]
ALL = TIER_A + ["Application_Code_Defect", "Performance_Fault", "Infrastructure_Fault"]
STARTUP = {
    "ErrImagePull",
    "ImagePullBackOff",
    "CreateContainerConfigError",
    "ContainerCreating",
    "InvalidImageName",
}


def predict_extended(view):
    """Untuned natural extension: not-Ready node -> Infrastructure; alerts -> Performance if the
    evidence mentions network/latency/cpu saturation... else Code defect; then the base rules."""
    nodes = [
        o.text.split() for o in view.observations if o.id.startswith("nodes-") and o.id != "nodes-0"
    ]
    if any(len(n) > 1 and n[1].startswith("NotReady") for n in nodes):
        return "Infrastructure_Fault"
    alerts = " ".join(o.text for o in view.observations if o.id.startswith("alert-"))
    if alerts:
        return (
            "Performance_Fault"
            if any(w in alerts.upper() for w in ("NETWORK", "LATENCY", "DELAY", "PACKET"))
            else "Application_Code_Defect"
        )
    return predict(view)


def predict(view):
    pods = [
        o.text.split() for o in view.observations if o.id.startswith("pod-") and o.id != "pod-0"
    ]
    status = {p[2] for p in pods if len(p) > 2}
    if "Pending" in status:
        return "Scheduling_Fault"
    if status & STARTUP:
        return "Startup_Fault"
    if any(
        len(p) > 3
        and (
            p[2] not in {"Running", "Completed"}
            or p[1].split("/")[0] != p[1].split("/")[1]
            or (p[3].isdigit() and int(p[3]) > 0)
        )
        for p in pods
    ):
        return "Runtime_Fault"
    deploys = [
        o.text.split()
        for o in view.observations
        if o.id.startswith("deployments-") and o.id != "deployments-0"
    ]
    if any(len(d) > 1 and d[1].split("/")[0] != d[1].split("/")[1] for d in deploys):
        return "Admission_Fault"
    return "Service_Routing_Fault"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--all-categories", action="store_true")
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--strata", nargs="+", default=list(DEV_STRATA), choices=list(DEV_STRATA))
    args = parser.parse_args()
    verify_pin(args.repo)
    assignment = Assignment.load(args.assignment)
    conf = collections.defaultdict(collections.Counter)
    for meta in sorted((args.repo / "benchmark").glob("*/*/*/metadata.json")):
        rel = meta.parent.relative_to(args.repo / "benchmark")
        if rel.parts[0] not in assignment.systems:
            continue
        res = json.loads(meta.read_bytes())["result"]  # label read here only, for scoring
        if (
            assignment.tier(res["root_cause"]) != "A" and not args.all_categories
        ) or assignment.stratum(
            str(rel), res["root_cause"], res["fault_object"]
        ) not in args.strata:
            continue
        view = build_view(meta.parent, str(rel))
        conf[res["fault_taxonomy"]][(predict_extended if args.extended else predict)(view)] += 1
    total = sum(sum(c.values()) for c in conf.values())
    correct = sum(conf[c][c] for c in conf)
    f1 = []
    classes = ALL if args.all_categories else TIER_A
    for c in classes:
        tp = conf[c][c]
        fp = sum(conf[o][c] for o in conf if o != c)
        fn = sum(conf[c].values()) - tp
        f1.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
        print(
            f"{c:22s} n={sum(conf[c].values()):3d} acc={tp / max(1, sum(conf[c].values())):.2f} {dict(conf[c])}"
        )
    print(f"accuracy={correct / total:.3f} macro_f1={sum(f1) / len(f1):.3f} n={total}")


if __name__ == "__main__":
    main()
