"""Build Ahmad's A4 check 4 audit pack from the dev abstention set (DECISIONS A4).

30 withheld dev cases (5 per eligible category, at least 2 from U-val) plus 10 matched controls from other
sources, shuffled, answers hidden. Writes a readable markdown pack and a SEPARATE answer key. Cases are
rendered as the model sees them (one observation per line instead of JSON); the 48-type menu appears once at
the top for reference only. Dev strata only.
"""

import argparse
import collections
import json
import random
from pathlib import Path

from logmind.cloudops_split import DEV_STRATA
from logmind.schemas import PromptInput

PER_CATEGORY, N_CONTROLS = 5, 10


def select(records, seed):
    rng = random.Random(seed)
    withheld = [r for r in records if r["kind"] == "withheld"]
    controls = [r for r in records if r["kind"] == "control"]
    categories = sorted({r["category"] for r in withheld})
    chosen = []
    for cat in categories:
        pool = sorted((r for r in withheld if r["category"] == cat), key=lambda r: r["incident_id"])
        rng.shuffle(pool)
        first = next((r for r in pool if r["stratum"] == "U-val"), None)
        picked = [first] if first else []
        picked += [r for r in pool if r not in picked][: PER_CATEGORY - len(picked)]
        assert len(picked) == PER_CATEGORY, f"not enough withheld cases in {cat}"
        chosen += picked
    assert sum(r["stratum"] == "U-val" for r in chosen) >= 2, "need at least 2 U-val cases"
    used = {r["source_id"] for r in chosen}
    pool = sorted(
        (r for r in controls if r["source_id"] not in used), key=lambda r: r["incident_id"]
    )
    rng.shuffle(pool)
    by_cat = collections.defaultdict(list)
    for r in pool:
        by_cat[r["category"]].append(r)
    extra = []
    while len(extra) < N_CONTROLS:
        for cat in categories:
            if by_cat[cat] and len(extra) < N_CONTROLS:
                extra.append(by_cat[cat].pop())
    items = chosen + extra
    rng.shuffle(items)
    return items


def render_case(label, record):
    view = PromptInput.model_validate_json(record["view_json"])
    lines = [f"### {label}", ""]
    for o in view.observations:
        text = o.text.strip().replace("\n", "\n    ")
        lines.append(f"- `{o.id}` ({o.kind}): {text}")
    lines += [
        "",
        "Your judgement (tick one):",
        "- [ ] decidable: one root cause is clearly best. Which? `________`",
        "- [ ] ambiguous: two or more menu entries remain plausible. Which? `________`, `________`",
        "- [ ] cannot tell / other",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--menu", type=Path, default=Path("data/cloudops/root_cause_menu.json"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261128)
    args = parser.parse_args()
    records = [json.loads(line) for line in args.cases.read_text().splitlines() if line]
    assert {r["stratum"] for r in records} <= set(DEV_STRATA), "dev strata only"
    items = select(records, args.seed)
    menu = json.loads(args.menu.read_bytes())
    args.out.mkdir(parents=True, exist_ok=True)
    head = [
        "# Abstention audit pack (A4 check 4)",
        "",
        "40 cases, shuffled, answers hidden (the answer key is a separate file). For each case decide whether the",
        "evidence supports ONE root cause from the menu below, or whether two or more remain plausible.",
        "Each case is shown as the model sees it, one observation per line (the model gets the same content as",
        "JSON). Pass condition for the withheld cases: at least 25 of the 30 hidden withheld cases judged ambiguous.",
        "",
        "## Menu (reference only; not part of the cases)",
        "",
        *[f"- **{t}**: {menu[t]['description']}" for t in sorted(menu)],
        "- **insufficient_evidence**: the evidence does not separate the listed root causes.",
        "",
        "## Cases",
        "",
    ]
    key, body = {}, []
    for i, r in enumerate(items, 1):
        label = f"A{i:02d}"
        body.append(render_case(label, r))
        key[label] = {
            "kind": r["kind"],
            "category": r["category"],
            "stratum": r["stratum"],
            "gold_root_cause": r["source_root_cause"],
            "incident_id": r["incident_id"],
            "source_id": r["source_id"],
        }
    (args.out / "audit_pack.md").write_text("\n".join(head + body) + "\n")
    (args.out / "audit_answer_key.json").write_text(
        json.dumps(key, indent=1, sort_keys=True) + "\n"
    )
    kinds = collections.Counter(v["kind"] for v in key.values())
    print(
        json.dumps(
            {
                "cases": len(key),
                **kinds,
                "u_val_withheld": sum(
                    v["stratum"] == "U-val" and v["kind"] == "withheld" for v in key.values()
                ),
            }
        )
    )


if __name__ == "__main__":
    main()
