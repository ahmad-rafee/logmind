"""Measure stage-1 prompt/sequence lengths and check training-prompt leakage (development strata only).

Training arm: TRAIN stratum with a sampled train-types-only menu (seeded). Evaluation arm: U-val and S-val
with the full menu. Reports tokens (pinned Qwen3 tokenizer, chat template) and the share that fits ceilings.
"""

import argparse
import json
import random
import statistics
from pathlib import Path

from logmind.cloudops_prompt import completion, evaluation_menu, messages, training_menu
from logmind.cloudops_split import Assignment, verify_pin
from logmind.cloudops_view import build_view

CEILINGS = (4096, 6144, 8192, 12288, 16384)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--menu", type=Path, default=Path("data/cloudops/root_cause_menu.json"))
    parser.add_argument("--revision", required=True)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--output", type=Path, help="write the length statistics as JSON")
    args = parser.parse_args()
    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(
        "Qwen/Qwen3-1.7B", revision=args.revision, local_files_only=True
    )
    verify_pin(args.repo)
    assignment = Assignment.load(args.assignment)
    menu = json.loads(args.menu.read_bytes())
    train_types = sorted(t for t, i in assignment.types.items() if i["split"] == "train")
    heldout = set(assignment.types) - set(train_types)
    rng = random.Random(args.seed)
    rows = {"train": [], "eval": []}
    eval_names = evaluation_menu(menu)  # one fixed order for every case (D12)
    for meta in sorted((args.repo / "benchmark").glob("*/*/*/metadata.json")):
        rel = meta.parent.relative_to(args.repo / "benchmark")
        if rel.parts[0] not in assignment.systems:
            continue
        res = json.loads(meta.read_bytes())["result"]
        stratum = assignment.stratum(str(rel), res["root_cause"], res["fault_object"])
        if stratum not in ("train", "U-val", "S-val"):
            continue
        view = build_view(meta.parent, str(rel))
        if stratum == "train":
            names = training_menu(res["root_cause"], train_types, rng)
            msgs = messages(view, names, menu)
            assert not set(names) & heldout, "held-out type leaked into a training menu"
            done = completion(view, res["root_cause"])
            assert not any(h in done for h in heldout)
            arm = "train"
        else:
            msgs = messages(view, eval_names, menu)
            done, arm = "", "eval"
        prompt = tok.apply_chat_template(
            msgs, tokenize=True, add_generation_prompt=True, enable_thinking=False
        )
        n = len(prompt["input_ids"]) if hasattr(prompt, "keys") else len(prompt)
        rows[arm].append((res["fault_taxonomy"], n + (len(tok.encode(done)) + 1 if done else 0)))
    stats = {}
    for arm, items in rows.items():
        lens = sorted(n for _, n in items)
        print(
            f"{arm}: n={len(lens)} median={statistics.median(lens):.0f} p90={lens[int(0.9 * len(lens))]} max={lens[-1]}"
        )
        for c in CEILINGS:
            print(f"   <= {c:5d}: {sum(n <= c for n in lens) / len(lens):.3f}")
        stats[arm] = {
            "n": len(lens),
            "median": statistics.median(lens),
            "p90": lens[int(0.9 * len(lens))],
            "max": lens[-1],
            "share_over_8192": sum(n > 8192 for n in lens) / len(lens),
            "share_over_16384": sum(n > 16384 for n in lens) / len(lens),
            "n_over_16384": sum(n > 16384 for n in lens),
        }
    by_cat = {}
    for cat, n in rows["train"]:
        c = by_cat.setdefault(cat, [0, 0])
        c[0] += 1
        c[1] += n > 8192
    print("train sequences above 8192 by category (dropped if overlength is rejected):")
    for cat, (total, over) in sorted(by_cat.items()):
        print(f"   {cat:24s} {over:3d}/{total:3d}")
    if args.output:
        args.output.write_text(json.dumps(stats, indent=1, sort_keys=True) + "\n")
    print("leakage assertions passed: no held-out type in any training menu or target")


if __name__ == "__main__":
    main()
