"""A4 checks 1 and 2 and the no-events format baseline on the dev abstention sets (DECISIONS A4, A5).

Check 1 (coverage): withheld views must cover no milestone from M2 onward (strict component mapping, and a
decisive-only variant that also ignores the symptom list tables), keep M0-M1, and controls must keep their
source's coverage. Check 2 (retrieval): gold is a clear top-1 (cosine margin >= 0.05) in <= 20% of withheld
cases and >= 2 same-category types sit in the top-3 in >= 80%. Reads labels (milestones, gold types) for
validation only; dev strata only.
"""

import argparse
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloudops_build_abstention import load_cases, milestone_label  # noqa: E402
from cloudops_retrieval_baseline import cosine, tfidf  # noqa: E402
from cloudops_view_coverage import milestone_coverage, milestone_rank  # noqa: E402

from logmind.cloudops_split import DEV_STRATA, Assignment, verify_pin  # noqa: E402
from logmind.cloudops_view import build_view, opaque_id  # noqa: E402
from logmind.cloudops_withhold import no_events_baseline_abstains  # noqa: E402
from logmind.schemas import PromptInput  # noqa: E402

MARGIN, MAX_CLEAR_TOP1, MIN_SAME_CATEGORY_SHARE = 0.05, 0.20, 0.80


def rate(n, d):
    return round(n / d, 4) if d else None


def check_coverage(records, labels_by_source):
    out = {"withheld": collections.Counter(), "gaps": collections.defaultdict(collections.Counter)}
    ctrl_bad = 0
    for r in records:
        view = PromptInput.model_validate_json(r["view_json"])
        label = labels_by_source[r["source_id"]]
        if r["kind"] == "control":
            src = milestone_coverage(label, labels_by_source["views"][r["source_id"]])
            now = milestone_coverage(label, view)
            ctrl_bad += any(src[m] and not now[m] for m in src if milestone_rank(m) >= 2)
            continue
        w = out["withheld"]
        w["n"] += 1
        for mode, decisive in (("strict", False), ("decisive_only", True)):
            cov = milestone_coverage(label, view, decisive)
            late = {m: ok for m, ok in cov.items() if milestone_rank(m) >= 2}
            w[f"{mode}_no_late_coverage"] += not any(late.values())
            for m, ok in late.items():
                if ok:
                    out["gaps"][mode][f"{r['category']}:{m}"] += 1
        early = milestone_coverage(label, view)
        early_src = milestone_coverage(label, labels_by_source["views"][r["source_id"]])
        w["m0_m1_all_covered"] += all(ok for m, ok in early.items() if milestone_rank(m) <= 1)
        for m, ok in early_src.items():
            if milestone_rank(m) <= 1:
                w["m0_m1_source_covered"] += ok
                w["m0_m1_retained"] += ok and early[m]
    n = out["withheld"]["n"]
    return {
        "withheld_n": n,
        "strict_no_late_coverage": rate(out["withheld"]["strict_no_late_coverage"], n),
        "decisive_only_no_late_coverage": rate(
            out["withheld"]["decisive_only_no_late_coverage"], n
        ),
        "m0_m1_covered": rate(out["withheld"]["m0_m1_all_covered"], n),
        "m0_m1_milestones_retained_given_covered_in_original": rate(
            out["withheld"]["m0_m1_retained"], out["withheld"]["m0_m1_source_covered"]
        ),
        "control_coverage_violations": ctrl_bad,
        "strict_gaps": dict(out["gaps"]["strict"].most_common(15)),
        "decisive_only_gaps": dict(out["gaps"]["decisive_only"].most_common(15)),
    }


def text_of(view: PromptInput) -> str:
    return "\n".join(o.text for o in view.observations)


def check_retrieval(records, menu):
    names = sorted(menu)
    docs = [t.replace("_", " ") + ". " + menu[t]["description"] for t in names]
    rows = [r for r in records if r["kind"] == "withheld"]
    texts = [text_of(PromptInput.model_validate_json(r["view_json"])) for r in rows]
    vec = tfidf(texts + docs)
    dvecs = [vec(d) for d in docs]
    per_type = collections.defaultdict(lambda: collections.Counter())
    for r, text in zip(rows, texts, strict=True):
        v = vec(text)
        sims = [cosine(v, d) for d in dvecs]
        order = sorted(range(len(names)), key=lambda i: -sims[i])
        gold, cat = r["source_root_cause"], r["category"]
        clear = names[order[0]] == gold and sims[order[0]] - sims[order[1]] >= MARGIN
        same_cat = sum(menu[names[i]]["category"] == cat for i in order[:3])
        c = per_type[gold]
        c["n"] += 1
        c["clear_top1"] += clear
        c["top1"] += names[order[0]] == gold
        c["same_category_ge2"] += same_cat >= 2
    n = sum(c["n"] for c in per_type.values())
    clear_total = sum(c["clear_top1"] for c in per_type.values())
    cat_total = sum(c["same_category_ge2"] for c in per_type.values())
    failing = sorted(
        t
        for t, c in per_type.items()
        if c["clear_top1"] / c["n"] > MAX_CLEAR_TOP1
        or c["same_category_ge2"] / c["n"] < MIN_SAME_CATEGORY_SHARE
    )
    return {
        "withheld_n": n,
        "clear_top1_rate": rate(clear_total, n),
        "top1_rate": rate(sum(c["top1"] for c in per_type.values()), n),
        "same_category_ge2_in_top3": rate(cat_total, n),
        "pass": clear_total / n <= MAX_CLEAR_TOP1 and cat_total / n >= MIN_SAME_CATEGORY_SHARE,
        "per_type": {t: {k: v for k, v in c.items()} for t, c in sorted(per_type.items())},
        "types_failing_individually": failing,
    }


def prf(tp, fp, fn):
    p, r = tp / (tp + fp) if tp + fp else 0.0, tp / (tp + fn) if tp + fn else 0.0
    return {
        "precision": round(p, 4),
        "recall": round(r, 4),
        "f1": round(2 * p * r / (p + r), 4) if p + r else 0.0,
    }


def format_baseline(records, source_views, all_dev_views):
    flag = lambda v: no_events_baseline_abstains(v)  # noqa: E731
    withheld = [
        PromptInput.model_validate_json(r["view_json"]) for r in records if r["kind"] == "withheld"
    ]
    controls = [
        PromptInput.model_validate_json(r["view_json"]) for r in records if r["kind"] == "control"
    ]
    originals = list(source_views.values())
    tp = sum(map(flag, withheld))
    out = {"withheld_recall": rate(tp, len(withheld))}
    for name, negatives in (
        ("controls", controls),
        ("originals_of_sources", originals),
        ("all_dev_originals", all_dev_views),
    ):
        fp = sum(map(flag, negatives))
        out[f"false_abstention_on_{name}"] = rate(fp, len(negatives))
        out[f"prf_vs_{name}"] = prf(tp, fp, len(withheld) - tp)
        out[f"n_{name}"] = len(negatives)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--menu", type=Path, default=Path("data/cloudops/root_cause_menu.json"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    verify_pin(args.repo)
    assignment = Assignment.load(args.assignment)
    menu = json.loads(args.menu.read_bytes())
    records = [json.loads(line) for line in args.cases.read_text().splitlines() if line]
    assert {r["stratum"] for r in records} <= set(DEV_STRATA), "dev strata only"
    cases = load_cases(args.repo, assignment, DEV_STRATA)
    by_source = {opaque_id(c["rel"]): c for c in cases}
    all_views = {sid: build_view(c["case_dir"], c["rel"]) for sid, c in by_source.items()}
    used = {r["source_id"] for r in records}
    labels = {sid: milestone_label(args.repo, by_source[sid]["rel"]) for sid in used}
    labels["views"] = {sid: all_views[sid] for sid in used}
    result = {
        "check1_coverage": check_coverage(records, labels),
        "check2_retrieval": check_retrieval(records, menu),
        "format_baseline_no_events": format_baseline(
            records, {sid: all_views[sid] for sid in used}, list(all_views.values())
        ),
    }
    text = json.dumps(result, indent=1, sort_keys=True)
    if args.output:
        args.output.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
