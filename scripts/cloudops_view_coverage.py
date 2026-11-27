"""Check whether the draft view contains the evidence Cloud-OpsBench milestones call decisive.

A milestone is covered when some admissible tool use maps to a view component that is present
(and its evidence patterns, if any, match the view text). Tools the view does not carry are
reported as unsupported. Milestone files are read here for validation only; build_view never
opens them. Development splits only.
"""

import argparse
import collections
import json
import re
from pathlib import Path

from logmind.cloudops_split import DEV_STRATA, Assignment, verify_pin
from logmind.cloudops_view import build_view

TABLE_ALIASES = {
    "deployments": "deployments",
    "deployment": "deployments",
    "deploy": "deployments",
    "replicasets": "replicasets",
    "replicaset": "replicasets",
    "rs": "replicasets",
    "services": "services",
    "service": "services",
    "svc": "services",
    "endpoints": "endpoints",
    "node": "nodes",
    "nodes": "nodes",
    "resourcequota": "resourcequota",
    "resourcequotas": "resourcequota",
    "quota": "resourcequota",
    "quotas": "resourcequota",
}


def component_text(view, tool, args, rtype):
    """Text of only the observations the tool use maps to (patterns must match here, not anywhere)."""
    obs = view.observations
    if tool == "GetResources" and set(rtype) & {"pod", "pods"}:
        sel = [o for o in obs if o.id.startswith("pod-")]
    elif tool == "GetResources" and set(rtype) & {"event", "events"}:
        sel = [o for o in obs if o.kind == "event"]
    elif tool == "DescribeResource":
        sel = [o for o in obs if o.id.startswith("describe-")]
    elif tool == "GetErrorLogs":
        sel = [o for o in obs if o.details.get("service") == args.get("service_name")]
    elif tool == "GetAlerts":
        sel = [o for o in obs if o.id.startswith("alert-")]
    else:
        sel = [
            o
            for o in obs
            if o.id.split("-")[0] in set(TABLE_ALIASES.values())
            and o.id.split("-")[0] in {TABLE_ALIASES.get(t) for t in rtype}
        ]
    return "\n".join(o.text for o in sel)


def covered(use, view, _unused=None):
    tool, args = use["tool_name"], use["arguments"]
    ids = [o.id for o in view.observations]
    rtype = args.get("resource_type")
    rtype = rtype if isinstance(rtype, list) else [rtype]
    patterns = use.get("evidence_patterns", [])
    if tool == "GetResources" and set(rtype) & {"pod", "pods"}:
        ok = True
    elif tool == "GetResources" and set(rtype) & {"event", "events"}:
        ok = any(o.kind == "event" for o in view.observations)
    elif tool == "DescribeResource" and set(rtype) & {"pod", "pods"}:
        name = args.get("name", "")
        described = [o for o in view.observations if o.id.startswith("describe-")]
        ok = bool(described) if not name else any(name in o.text for o in described)
    elif tool == "GetResources" and set(rtype) & set(TABLE_ALIASES):
        prefix = next(TABLE_ALIASES[t] for t in rtype if t in TABLE_ALIASES)
        ok = any(i.startswith(prefix + "-") for i in ids)
    elif tool == "GetErrorLogs":
        ok = any(o.details.get("service") == args.get("service_name") for o in view.observations)
    elif tool == "GetAlerts":
        ok = (
            any(i.startswith("alert-") for i in ids) or not patterns
        )  # empty alerts are conveyed by absence
    else:
        return (
            False,
            f"{tool}:{','.join(map(str, rtype)) if tool in ('GetResources', 'DescribeResource') else ''}",
        )
    text = component_text(view, tool, args, rtype)
    for p in patterns:
        if p["kind"] == "literal" and p["value"] not in text:
            return False, "pattern"
        if p["kind"] == "regex" and not re.search(p["value"], text):
            return False, "pattern"
    return ok, "" if ok else f"{tool}:absent"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--strata", nargs="+", default=list(DEV_STRATA), choices=list(DEV_STRATA))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    verify_pin(args.repo)
    assignment = Assignment.load(args.assignment)
    per_cat = collections.defaultdict(lambda: collections.Counter())
    miss = collections.defaultdict(collections.Counter)
    for mp in sorted((args.repo / "process-label").glob("*/*/*/milestone.json")):
        rel = mp.parent.relative_to(args.repo / "process-label")
        if rel.parts[0] not in assignment.systems:
            continue
        label = json.loads(mp.read_bytes())
        if (
            assignment.stratum(
                str(rel), label["result"]["root_cause"], label["result"]["fault_object"]
            )
            not in args.strata
        ):
            continue
        case_dir = args.repo / "benchmark" / rel
        view = build_view(case_dir, str(rel))
        text = "\n".join(o.text for o in view.observations)
        cat = label["result"]["fault_taxonomy"]
        c = per_cat[cat]
        c["cases"] += 1
        all_ok = True
        for m in label["milestones"]:
            results = [covered(u, view, text) for u in m["admissible_tool_uses"]]
            ok = any(r[0] for r in results)
            c[f"covered:{m['id']}"] += ok
            c[f"total:{m['id']}"] += 1
            if not ok:
                all_ok = False
                for r in results:
                    miss[cat][f"{m['id']}:{r[1]}"] += 1
        c["all_milestones"] += all_ok
    summary = {}
    for cat, c in sorted(per_cat.items()):
        n = c["cases"]
        ms = {
            k.split(":")[1]: round(c[k] / c["total:" + k.split(":")[1]], 2)
            for k in sorted(c)
            if k.startswith("covered:")
        }
        summary[cat] = {
            "cases": n,
            "all_milestones": round(c["all_milestones"] / n, 3),
            "per_milestone": ms,
            "top_gaps": dict(miss[cat].most_common(6)),
        }
        print(f"{cat:22s} n={n:3d} all={c['all_milestones'] / n:.2f} per-milestone={ms}")
        print("    gaps:", dict(miss[cat].most_common(5)))
    if args.output:
        args.output.write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
