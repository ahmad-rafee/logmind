"""A4 checks 1 and 2, relative M0-M1 retention, event validator and trivial baselines on the dev abstention sets
(DECISIONS A4, A5, A7).

Check 1 (coverage): withheld views must cover no milestone from M2 onward (strict component mapping, and a
decisive-only variant that also ignores the symptom list tables), keep M0-M1, and controls must keep their
source's coverage. Check 2 (retrieval): gold is a clear top-1 (cosine margin >= 0.05) in <= 20% of withheld
cases and >= 2 same-category types sit in the top-3 in >= 80%. Reads labels (milestones, gold types) for
validation only; dev strata only.
"""

import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cloudops_build_abstention import load_cases, milestone_label  # noqa: E402
from cloudops_retrieval_baseline import cosine, tfidf  # noqa: E402
from cloudops_view_coverage import milestone_coverage, milestone_rank  # noqa: E402

from logmind.cloudops_split import DEV_STRATA, Assignment, verify_pin  # noqa: E402
from logmind.cloudops_view import build_view, opaque_id  # noqa: E402
from logmind.cloudops_withhold import (  # noqa: E402
    event_count,
    event_reason,
    no_events_baseline_abstains,
    no_warning_baseline_abstains,
    view_tokens,
)
from logmind.schemas import PromptInput  # noqa: E402

MARGIN, MAX_CLEAR_TOP1, MIN_SAME_CATEGORY_SHARE = 0.05, 0.20, 0.80
MIN_RETENTION = 0.95  # A7: relative M0-M1 bar (withheld vs the same sources' originals)
STOP_F1 = 0.75  # A7: any trivial baseline at or above this stops the build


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
        w["m0_m1_original_all_covered"] += all(
            ok for m, ok in early_src.items() if milestone_rank(m) <= 1
        )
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
        "m0_m1_withheld_all_covered_per_case": rate(out["withheld"]["m0_m1_all_covered"], n),
        "m0_m1_original_all_covered_per_case": rate(
            out["withheld"]["m0_m1_original_all_covered"], n
        ),
        "m0_m1_relative_retention": rate(
            out["withheld"]["m0_m1_retained"], out["withheld"]["m0_m1_source_covered"]
        ),
        "m0_m1_relative_retention_pass": out["withheld"]["m0_m1_retained"]
        >= MIN_RETENTION * out["withheld"]["m0_m1_source_covered"],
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
        # A7(3): the clear-top-1 criterion is the pass bar; same-category top-3 is weak evidence only
        "pass": clear_total / n <= MAX_CLEAR_TOP1,
        "same_category_ge2_in_top3_meets_080_weak_evidence": cat_total / n
        >= MIN_SAME_CATEGORY_SHARE,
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


def validate_events(records, labels_by_source):
    """Offline validator (A7): no event left in a withheld view may match an M2+ evidence pattern of its source.

    Milestone files are read here only; they never shape the model input. Also lists the (type, reason) rows
    that remain per fault type, to eyeball decisive-looking leftovers.
    """
    hits, patterns_seen = collections.Counter(), 0
    leftovers: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for r in records:
        if r["kind"] != "withheld":
            continue
        view = PromptInput.model_validate_json(r["view_json"])
        events = [o for o in view.observations if o.kind == "event"]
        for o in events:
            leftovers[r["source_root_cause"]][event_reason(o)] += 1
        for m in labels_by_source[r["source_id"]]["milestones"]:
            if milestone_rank(m["id"]) < 2:
                continue
            for use in m["admissible_tool_uses"]:
                for pat in use.get("evidence_patterns", []):
                    patterns_seen += 1
                    for o in events:
                        hit = (
                            pat["value"] in o.text
                            if pat["kind"] == "literal"
                            else re.search(pat["value"], o.text)
                        )
                        if hit:
                            hits[f"{r['source_root_cause']}:{m['id']}"] += 1
    return {
        "late_evidence_patterns_seen": patterns_seen,
        "pattern_hits_in_remaining_events": sum(hits.values()),
        "hits_by_type_milestone": dict(hits.most_common(20)),
        "remaining_event_reasons_by_type": {
            t: dict(c.most_common()) for t, c in sorted(leftovers.items())
        },
    }


def best_threshold(pos, neg):
    """Best single-threshold rule on a numeric feature (either direction), optimistic: fit on the same data."""
    best = None
    for direction in ("<=", ">="):
        for t in sorted(set(pos) | set(neg)):
            flag = (lambda x, t=t: x <= t) if direction == "<=" else (lambda x, t=t: x >= t)
            tp = sum(map(flag, pos))
            fp = sum(map(flag, neg))
            cand = (prf(tp, fp, len(pos) - tp)["f1"], direction, t)
            if best is None or cand[0] > best[0]:
                best = cand
    return best


def baselines(records, source_views, all_dev_views, count):
    """Trivial baselines, positive class = withheld. P/R/F1 vs controls and vs all dev originals."""
    views = {
        k: [PromptInput.model_validate_json(r["view_json"]) for r in records if r["kind"] == k]
        for k in ("withheld", "control")
    }
    by_source = {
        k: {
            r["source_id"]: PromptInput.model_validate_json(r["view_json"])
            for r in records
            if r["kind"] == k
        }
        for k in ("withheld", "control")
    }
    originals = list(source_views.values())
    features = {
        "event_count": event_count,
        "view_tokens": lambda v: view_tokens(v, count),
    }
    rules = {
        "no_events": no_events_baseline_abstains,
        "no_warning_events": no_warning_baseline_abstains,
    }
    detail = {}
    for name, feat in features.items():
        f1, direction, thr = best_threshold(
            [feat(v) for v in views["withheld"]], [feat(v) for v in views["control"]]
        )
        detail[name] = {
            "rule": f"abstain iff {name} {direction} {thr}",
            "fit": "withheld vs controls",
        }
        rules[name] = lambda v, feat=feat, d=direction, t=thr: (
            feat(v) <= t if d == "<=" else feat(v) >= t
        )
    out = {}
    for name, flag in rules.items():
        tp = sum(map(flag, views["withheld"]))
        entry = {**detail.get(name, {}), "withheld_recall": rate(tp, len(views["withheld"]))}
        for neg_name, negatives in (
            ("controls", views["control"]),
            ("originals_of_sources", originals),
            ("all_dev_originals", all_dev_views),
        ):
            fp = sum(map(flag, negatives))
            entry[f"false_abstention_on_{neg_name}"] = rate(fp, len(negatives))
            entry[f"prf_vs_{neg_name}"] = prf(tp, fp, len(views["withheld"]) - tp)
        out[name] = entry
    pairs = [sid for sid in by_source["withheld"] if sid in by_source["control"]]
    out["paired"] = {
        "n_pairs": len(pairs),
        "withheld_shorter_than_control_tokens": rate(
            sum(
                view_tokens(by_source["withheld"][s], count)
                < view_tokens(by_source["control"][s], count)
                for s in pairs
            ),
            len(pairs),
        ),
        "withheld_fewer_events_than_control": rate(
            sum(
                event_count(by_source["withheld"][s]) < event_count(by_source["control"][s])
                for s in pairs
            ),
            len(pairs),
        ),
    }
    out["max_f1_vs_controls"] = max(
        e["prf_vs_controls"]["f1"]
        for k, e in out.items()
        if k != "paired" and isinstance(e, dict) and "prf_vs_controls" in e
    )
    out["stop_rule_tripped"] = out["max_f1_vs_controls"] >= STOP_F1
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
    parser.add_argument("--revision", default="70d244cc86ccca08cf5af4e1e306ecf908b1ad5e")
    args = parser.parse_args()
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(
        "Qwen/Qwen3-1.7B", revision=args.revision, local_files_only=True
    )
    count = lambda text: len(tok.encode(text))  # noqa: E731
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
        "event_validator": validate_events(records, labels),
        "baselines": baselines(
            records, {sid: all_views[sid] for sid in used}, list(all_views.values()), count
        ),
    }
    text = json.dumps(result, indent=1, sort_keys=True)
    if args.output:
        args.output.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
