"""Build the dev-strata bundle for GPU runs on Colab (train, U-val, S-val only; never test strata).

Outputs (under --out):
  bundle/cases.jsonl     one record per case: id, stratum, category, view_json, and (train only) root_cause
                         plus EPOCHS pre-sampled train-types-only menus; eval records carry NO gold label
                         and no menu (one fixed eval order is stored in bundle_info.json)
  bundle/menu.json       definitions for all 48 types (plus the always-last insufficient_evidence entry rendered by render.py)
  bundle/render.py       prompt renderer (identical to logmind.cloudops_prompt; tested for equality)
  bundle/bundle_info.json
  local/labels_dev.json  gold labels of the eval strata, kept local for scoring (not uploaded)
  manifest.json          sha256 of every bundle file, counts and pins (the committed record)
"""

import argparse
import hashlib
import json
import random
import subprocess
from pathlib import Path

from logmind.cloudops_prompt import (
    ABSTAIN,
    ABSTAIN_DEFINITION,
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    evaluation_menu,
    training_menu,
)
from logmind.cloudops_split import DEV_STRATA, Assignment, verify_pin
from logmind.cloudops_view import build_view

EPOCHS = 3
RENDER_PY = (
    '''"""Prompt renderer for the Colab bundle (mirrors logmind.cloudops_prompt.messages / completion)."""
import json

SYSTEM_PROMPT = __SYSTEM_PROMPT__


ABSTAIN = __ABSTAIN__
ABSTAIN_DEFINITION = __ABSTAIN_DEFINITION__


def render_menu(names, menu):
    lines = [f"- {n}: {menu[n]['description']}" for n in names]
    lines.append(f"- {ABSTAIN}: {ABSTAIN_DEFINITION}")
    return "\\n".join(lines)


def messages(view_json, names, menu):
    user = "MENU:\\n" + render_menu(names, menu) + "\\n\\nINCIDENT:\\n" + view_json
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


def completion(incident_id, root_cause, uncertain=False):
    return json.dumps({"incident_id": incident_id, "root_cause": root_cause, "uncertain": uncertain},
                      separators=(",", ":"))
'''.replace("__SYSTEM_PROMPT__", repr(SYSTEM_PROMPT))
    .replace("__ABSTAIN__", repr(ABSTAIN))
    .replace("__ABSTAIN_DEFINITION__", repr(ABSTAIN_DEFINITION))
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Cloud-OpsBench checkout")
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--menu", type=Path, default=Path("data/cloudops/root_cause_menu.json"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--manifest", type=Path, default=Path("data/cloudops/colab_bundle_manifest.json")
    )
    parser.add_argument("--seed", type=int, default=20261126)
    args = parser.parse_args()

    verify_pin(args.repo)
    assignment = Assignment.load(args.assignment)
    menu = json.loads(args.menu.read_bytes())
    train_types = sorted(t for t, i in assignment.types.items() if i["split"] == "train")
    heldout = set(assignment.types) - set(train_types)
    bundle, local = args.out / "bundle", args.out / "local"
    bundle.mkdir(parents=True, exist_ok=True)
    local.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    records, labels, counts = [], {}, {}
    for meta in sorted((args.repo / "benchmark").glob("*/*/*/metadata.json")):
        rel = meta.parent.relative_to(args.repo / "benchmark")
        if rel.parts[0] not in assignment.systems:
            continue
        res = json.loads(meta.read_bytes())["result"]
        stratum = assignment.stratum(str(rel), res["root_cause"], res["fault_object"])
        if stratum not in DEV_STRATA:
            continue
        view = build_view(meta.parent, str(rel))
        view_json = json.dumps(view.model_dump(), ensure_ascii=False)
        assert str(rel) not in view_json and "/".join(rel.parts[1:]) not in view_json, (
            "case path leaked into the view"
        )
        rec = {
            "incident_id": view.incident_id,
            "stratum": stratum,
            "category": res["fault_taxonomy"],
            "view_json": view_json,
        }
        if stratum == "train":
            menus = [training_menu(res["root_cause"], train_types, rng) for _ in range(EPOCHS)]
            assert all(not set(m) & heldout for m in menus), (
                "held-out type leaked into a training menu"
            )
            rec.update(root_cause=res["root_cause"], train_menus=menus)
        else:
            labels[view.incident_id] = {
                "root_cause": res["root_cause"],
                "category": res["fault_taxonomy"],
                "stratum": stratum,
                "fault_object": res["fault_object"],
            }
        counts[stratum] = counts.get(stratum, 0) + 1
        records.append(rec)
    records.sort(key=lambda r: r["incident_id"])
    assert len({r["incident_id"] for r in records}) == len(records)
    assert not any(r["stratum"].endswith("test") for r in records)
    assert all("root_cause" not in r for r in records if r["stratum"] != "train")

    (bundle / "cases.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
    )
    (bundle / "menu.json").write_text(
        json.dumps(menu, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    )
    (bundle / "render.py").write_text(RENDER_PY)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    source = subprocess.run(
        ["git", "-C", str(args.repo), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    info = {
        "prompt_version": PROMPT_VERSION,
        "epochs_of_menus": EPOCHS,
        "seed": args.seed,
        "counts": counts,
        "split_revision": assignment.revision,
        "train_types": train_types,
        "eval_menu_order": evaluation_menu(menu),
        "eval_menu_order_alt": evaluation_menu(menu, "alt"),
        "note": "dev strata only; eval records carry no gold labels; one fixed eval menu order (all 48 types) in bundle_info",
    }
    (bundle / "bundle_info.json").write_text(json.dumps(info, indent=1, sort_keys=True) + "\n")
    (local / "labels_dev.json").write_text(json.dumps(labels, indent=1, sort_keys=True) + "\n")
    files = {p.name: sha(p) for p in sorted(bundle.iterdir())}
    manifest = {
        "files": files,
        "counts": counts,
        "logmind_commit_at_build": commit,
        "cloudopsbench_commit": source,
        "split_assignment_sha256": sha(args.assignment),
        "menu_sha256": sha(args.menu),
        "prompt_version": PROMPT_VERSION,
        "bytes": {p.name: p.stat().st_size for p in sorted(bundle.iterdir())},
    }
    args.manifest.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"counts": counts, "bytes": manifest["bytes"]}, indent=1))


if __name__ == "__main__":
    main()
