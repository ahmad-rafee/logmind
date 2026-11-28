"""Build the abstention (withheld) and matched-control cases for Cloud-OpsBench Boutique (DECISIONS A1-A2).

Dev mode (default) builds the train, U-val and S-val sets. `--freeze-test` builds the U-test and S-test sets
ONCE, at the data freeze: it writes the cases file but prints COUNTS ONLY (nobody inspects test views).
The view code never opens metadata.json or process-label/; this script reads labels only to decide eligibility
and (validation only) milestone coverage for the control invariant.
"""

import argparse
import collections
import hashlib
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloudops_view_coverage import milestone_coverage, milestone_rank  # noqa: E402

from logmind.cloudops_split import DEV_STRATA, TEST_STRATA, Assignment, verify_pin  # noqa: E402
from logmind.cloudops_view import build_view  # noqa: E402
from logmind.cloudops_withhold import (  # noqa: E402
    ABSTENTION_TARGET,
    eligible,
    matched_control,
    priority_order,
    view_tokens,
    wanted_per_group,
    withhold,
)

DEFAULT_SEED = 20261128


def load_cases(repo: Path, assignment: Assignment, strata) -> list[dict]:
    cases = []
    for meta in sorted((repo / "benchmark").glob("*/*/*/metadata.json")):
        rel = meta.parent.relative_to(repo / "benchmark")
        if rel.parts[0] not in assignment.systems:
            continue
        res = json.loads(meta.read_bytes())["result"]
        stratum = assignment.stratum(str(rel), res["root_cause"], res["fault_object"])
        if stratum in strata:
            cases.append(
                {
                    "rel": str(rel),
                    "case_dir": meta.parent,
                    "category": res["fault_taxonomy"],
                    "root_cause": res["root_cause"],
                    "fault_object": res["fault_object"],
                    "stratum": stratum,
                }
            )
    return cases


def milestone_label(repo: Path, rel: str) -> dict:
    return json.loads((repo / "process-label" / rel / "milestone.json").read_bytes())


def control_keeps_coverage(src: dict[str, bool], ctrl: dict[str, bool]) -> bool:
    """A control must keep every M2-and-later milestone its source covers (A2)."""
    return all(ctrl.get(m, False) or not ok for m, ok in src.items() if milestone_rank(m) >= 2)


def build_sets(cases, count, seed, view_for, coverage_for, extra_excluded=()):
    """Select sources and build withheld + control records. Injected callables keep this testable."""
    records, stats = [], collections.defaultdict(collections.Counter)
    ratios = []
    groups = collections.defaultdict(list)
    for c in cases:
        if eligible(c["root_cause"], c["category"], extra_excluded):
            groups[(c["stratum"], c["category"])].append(c)
    for (stratum, category), pool in sorted(groups.items()):
        target = wanted_per_group(len(pool))
        stats[f"{stratum}|{category}"]["eligible_sources"] = len(pool)
        stats[f"{stratum}|{category}"]["target"] = target
        kept = 0
        for c in priority_order(pool, f"{seed}/{stratum}/{category}"):
            if kept >= target:
                break
            view = view_for(c)
            withheld, removed = withhold(view)
            removed_tokens = view_tokens(view, count) - view_tokens(withheld, count)
            key = stats[f"{stratum}|{category}"]
            if removed_tokens <= 0:
                key["dropped_nothing_removed"] += 1
                continue
            control = matched_control(view, removed_tokens, count, removed)
            if not control.ok:
                key["dropped_fallback"] += 1
                continue
            if not control_keeps_coverage(coverage_for(c, view), coverage_for(c, control.view)):
                key["dropped_coverage_invariant"] += 1
                continue
            common = {
                "source_id": view.incident_id,
                "stratum": stratum,
                "category": category,
                "source_root_cause": c["root_cause"],
            }
            records.append(
                {
                    **common,
                    "incident_id": withheld.incident_id,
                    "kind": "withheld",
                    "root_cause": ABSTENTION_TARGET["root_cause"],
                    "uncertain": True,
                    "removed_tokens": removed_tokens,
                    "removed_components": removed,
                    "view_json": json.dumps(withheld.model_dump(), ensure_ascii=False),
                }
            )
            records.append(
                {
                    **common,
                    "incident_id": control.view.incident_id,
                    "kind": "control",
                    "root_cause": c["root_cause"],
                    "uncertain": False,
                    "removed_tokens": control.removed_tokens,
                    "target_tokens": removed_tokens,
                    "removed_ids": control.removed_ids,
                    "view_json": json.dumps(control.view.model_dump(), ensure_ascii=False),
                }
            )
            ratios.append(control.removed_tokens / removed_tokens)
            key["pairs"] += 1
            kept += 1
    records.sort(key=lambda r: (r["stratum"], r["kind"], r["incident_id"]))
    summary = {
        "groups": {k: dict(v) for k, v in sorted(stats.items())},
        "pairs_by_stratum": dict(
            collections.Counter(r["stratum"] for r in records if r["kind"] == "withheld")
        ),
        "pairs_by_category": dict(
            collections.Counter(r["category"] for r in records if r["kind"] == "withheld")
        ),
        "dropped_fallback": sum(v.get("dropped_fallback", 0) for v in stats.values()),
        "dropped_coverage_invariant": sum(
            v.get("dropped_coverage_invariant", 0) for v in stats.values()
        ),
        "dropped_nothing_removed": sum(v.get("dropped_nothing_removed", 0) for v in stats.values()),
        "control_size_ratio": {
            "min": round(min(ratios), 3) if ratios else None,
            "median": round(statistics.median(ratios), 3) if ratios else None,
            "max": round(max(ratios), 3) if ratios else None,
        },
    }
    return records, summary


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_summary(summary: dict, records: list[dict]) -> dict:
    """Numbers only: safe to print for the test strata."""
    by = collections.Counter((r["stratum"], r["category"], r["kind"]) for r in records)
    return {
        "pairs_by_stratum": summary["pairs_by_stratum"],
        "pairs_by_category": summary["pairs_by_category"],
        "withheld_by_stratum_category": {
            f"{s}|{c}": n for (s, c, k), n in sorted(by.items()) if k == "withheld"
        },
        "controls_by_stratum_category": {
            f"{s}|{c}": n for (s, c, k), n in sorted(by.items()) if k == "control"
        },
        "dropped_fallback": summary["dropped_fallback"],
        "dropped_coverage_invariant": summary["dropped_coverage_invariant"],
        "dropped_nothing_removed": summary["dropped_nothing_removed"],
        "control_size_ratio": summary["control_size_ratio"],
    }


def write_outputs(out: Path, records, summary, name: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    cases = out / f"{name}.jsonl"
    cases.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument(
        "--exclusions", type=Path, default=Path("data/cloudops/abstention_exclusions.json")
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, help="committed manifest copy (dev mode)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--revision", default="70d244cc86ccca08cf5af4e1e306ecf908b1ad5e")
    parser.add_argument(
        "--freeze-test",
        action="store_true",
        help="build the U-test/S-test abstention sets once at the freeze; prints counts only",
    )
    args = parser.parse_args()
    from transformers import AutoTokenizer

    commit = verify_pin(args.repo)
    tok = AutoTokenizer.from_pretrained(
        "Qwen/Qwen3-1.7B", revision=args.revision, local_files_only=True
    )
    count = lambda text: len(tok.encode(text))  # noqa: E731
    assignment = Assignment.load(args.assignment)
    extra = json.loads(args.exclusions.read_bytes())["types"] if args.exclusions.exists() else []
    strata = TEST_STRATA if args.freeze_test else DEV_STRATA
    cases = load_cases(args.repo, assignment, strata)
    labels = {}

    def coverage_for(case, view):
        if case["rel"] not in labels:
            labels[case["rel"]] = milestone_label(args.repo, case["rel"])
        return milestone_coverage(labels[case["rel"]], view)

    records, summary = build_sets(
        cases, count, args.seed, lambda c: build_view(c["case_dir"], c["rel"]), coverage_for, extra
    )
    name = "abstention_test_cases" if args.freeze_test else "cases"
    path = write_outputs(args.out, records, summary, name)
    manifest = {
        "kind": "test-freeze" if args.freeze_test else "dev",
        "seed": args.seed,
        "split_assignment_sha256": sha256(args.assignment),
        "cloudopsbench_commit": commit,
        "extra_excluded_types": extra,
        "cases_sha256": sha256(path),
        "counts": count_summary(summary, records),
    }
    if not args.freeze_test:
        manifest["groups"] = summary["groups"]
    (args.out / ("manifest_test.json" if args.freeze_test else "manifest.json")).write_text(
        json.dumps(manifest, indent=1, sort_keys=True) + "\n"
    )
    if args.manifest and not args.freeze_test:
        args.manifest.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    print(json.dumps(manifest["counts"], indent=1, sort_keys=True))  # counts only


if __name__ == "__main__":
    main()
