"""Trivial status-only baseline over build_view output: how easy is the coarse 5-class label?

Uses only pod-* and deployments-* observations (no labels, no events/logs). If this scores high,
the coarse headline recreates the v1 "too easy" artifact. Development splits only.
"""

import argparse
import collections
import json
from pathlib import Path

from logmind.cloudops_view import build_view

TIER_A = ["Admission_Fault", "Runtime_Fault", "Scheduling_Fault", "Service_Routing_Fault", "Startup_Fault"]
STARTUP = {"ErrImagePull", "ImagePullBackOff", "CreateContainerConfigError", "ContainerCreating", "InvalidImageName"}


def predict(view):
    pods = [o.text.split() for o in view.observations if o.id.startswith("pod-") and o.id != "pod-0"]
    status = {p[2] for p in pods if len(p) > 2}
    if "Pending" in status:
        return "Scheduling_Fault"
    if status & STARTUP:
        return "Startup_Fault"
    if any(len(p) > 3 and (p[2] not in {"Running", "Completed"} or p[1].split("/")[0] != p[1].split("/")[1]
                           or (p[3].isdigit() and int(p[3]) > 0)) for p in pods):
        return "Runtime_Fault"
    deploys = [o.text.split() for o in view.observations if o.id.startswith("deployments-") and o.id != "deployments-0"]
    if any(len(d) > 1 and d[1].split("/")[0] != d[1].split("/")[1] for d in deploys):
        return "Admission_Fault"
    return "Service_Routing_Fault"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--assignment", type=Path, default=Path("data/cloudops/split_assignment.json"))
    parser.add_argument("--splits", nargs="+", default=["train", "val"], choices=["train", "val"])
    args = parser.parse_args()
    loaded = json.loads(args.assignment.read_bytes())
    info = {t: i for c in loaded["assignment"].values() for t, i in c.items()}
    conf = collections.defaultdict(collections.Counter)
    for meta in sorted((args.repo / "benchmark").glob("*/*/*/metadata.json")):
        rel = meta.parent.relative_to(args.repo / "benchmark")
        if rel.parts[0] not in loaded["systems"]:
            continue
        res = json.loads(meta.read_bytes())["result"]  # label read here only, for scoring
        i = info[res["root_cause"]]
        if i["tier"] != "A" or i["split"] not in args.splits:
            continue
        conf[res["fault_taxonomy"]][predict(build_view(meta.parent, str(rel)))] += 1
    total = sum(sum(c.values()) for c in conf.values())
    correct = sum(conf[c][c] for c in conf)
    f1 = []
    for c in TIER_A:
        tp = conf[c][c]
        fp = sum(conf[o][c] for o in conf if o != c)
        fn = sum(conf[c].values()) - tp
        f1.append(2 * tp / (2 * tp + fp + fn) if tp else 0.0)
        print(f"{c:22s} n={sum(conf[c].values()):3d} acc={tp / max(1, sum(conf[c].values())):.2f} {dict(conf[c])}")
    print(f"accuracy={correct / total:.3f} macro_f1={sum(f1) / len(f1):.3f} n={total}")


if __name__ == "__main__":
    main()
