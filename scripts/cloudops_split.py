"""Revised root-cause + target split of Cloud-OpsBench (see experiments/METHODOLOGY_V2_PROTOCOL.md, r2).

Two held-out strata, decided from label fields only (no model output, no evidence text):

  U (unseen type): whole root-cause types held out for validation/test. Sibling rules: a held-out type
    needs a family of at least 2, at most (family size - 1) members of a family may be held out, so at
    least one sibling always stays in train; test types need >= MIN_TEST_CASES cases, validation types
    >= MIN_VAL_CASES.
  S (seen type, unseen target): for train types with >= MIN_TARGETS distinct fault targets, one target
    (two when there are >= MIN_TARGETS_FOR_TWO) is held out for validation and for test, so near-duplicate
    injections never cross splits; skipped when a category's train share would fall below MIN_TRAIN_SHARE.

Types with a single target (e.g. namespace quotas) cannot join S; they are train or U only.
"""

import argparse
import collections
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from logmind.cloudops_split import verify_pin  # noqa: E402

MIN_TEST_CASES = 8
MIN_VAL_CASES = 4
MIN_TARGETS = 8
MIN_TARGETS_FOR_TWO = 10  # types with at least this many targets hold out two per split
MIN_TRAIN_SHARE = 0.4  # each category keeps at least this share of its cases in train
HELDOUT_CAP = 20  # U types keep at most this many cases (select_heldout; the rest are discarded)
TIER_A = {
    "Admission_Fault",
    "Scheduling_Fault",
    "Startup_Fault",
    "Runtime_Fault",
    "Service_Routing_Fault",
}

FAMILIES = {
    **{
        t: "quota"
        for t in (
            "namespace_cpu_quota_exceeded",
            "namespace_memory_quota_exceeded",
            "namespace_pod_quota_exceeded",
            "namespace_service_quota_exceeded",
            "namespace_storage_quota_exceeded",
        )
    },
    "missing_service_account": "service_account",
    **{
        t: "probe"
        for t in (
            "liveness_probe_incorrect_port",
            "liveness_probe_incorrect_protocol",
            "liveness_probe_incorrect_timing",
            "readiness_probe_incorrect_port",
            "readiness_probe_incorrect_protocol",
        )
    },
    "container_memory_limit_too_low": "oom",
    **{
        t: "image"
        for t in (
            "incorrect_image_reference",
            "missing_image_pull_secret",
            "image_registry_dns_failure",
        )
    },
    "volume_mount_permission_denied": "volume_mount",
    **{
        t: "placement"
        for t in (
            "node_selector_mismatch",
            "node_affinity_mismatch",
            "taint_toleration_mismatch",
            "pod_anti_affinity_conflict",
            "node_cordon_mismatch",
        )
    },
    **{t: "capacity" for t in ("cpu_capacity_mismatch", "memory_capacity_mismatch")},
    **{
        t: "storage"
        for t in (
            "pv_binding_occupied",
            "pvc_access_mode_mismatch",
            "pvc_capacity_mismatch",
            "pvc_selector_mismatch",
            "pvc_storage_class_mismatch",
        )
    },
    **{
        t: "service_config"
        for t in (
            "service_selector_mismatch",
            "service_port_mapping_mismatch",
            "service_protocol_mismatch",
            "service_env_var_address_mismatch",
        )
    },
    **{
        t: "code"
        for t in (
            "code_artificial_delay",
            "code_busy_loop",
            "code_excessive_file_reads",
            "code_excessive_file_writes",
            "code_memory_leak",
            "code_missing_parameter",
            "code_wrong_argument_order",
            "code_wrong_return",
        )
    },
    **{
        t: "infra"
        for t in (
            "containerd_unavailable",
            "kubelet_unavailable",
            "kube_proxy_unavailable",
            "kube_scheduler_unavailable",
        )
    },
    "pod_cpu_overload": "perf_pod",
    "pod_network_delay": "perf_pod",
    "node_network_delay": "perf_node",
    "node_network_packet_loss": "perf_node",
}


def collect(benchmark: Path, systems):
    cases = collections.defaultdict(
        lambda: {
            "category": None,
            "targets": collections.Counter(),
            "paths": collections.defaultdict(list),
        }
    )
    for path in sorted(benchmark.glob("*/*/*/metadata.json")):
        if path.relative_to(benchmark).parts[0] not in systems:
            continue
        r = json.loads(path.read_bytes())["result"]
        entry = cases[r["root_cause"]]
        entry["category"] = r["fault_taxonomy"]
        entry["targets"][r["fault_object"]] += 1
        entry["paths"][r["fault_object"]].append(str(path.parent.relative_to(benchmark)))
    return cases


def assign_unseen(types, seed):
    rng = random.Random(seed)
    family_size = collections.Counter(FAMILIES[t] for t in types)
    held_in_family = collections.Counter()
    split = {t: "train" for t in types}
    by_cat = collections.defaultdict(list)
    for t in sorted(types):
        by_cat[types[t]["category"]].append(t)
    for cat in sorted(by_cat):
        members = by_cat[cat]
        rng.shuffle(members)
        slots = 2 if len(members) >= 12 else 1
        category_total = sum(sum(types[t]["targets"].values()) for t in members)
        held_cases = 0
        for name, minimum in (("test", MIN_TEST_CASES), ("val", MIN_VAL_CASES)):
            taken = 0
            for t in members:
                fam = FAMILIES[t]
                n = sum(types[t]["targets"].values())
                if (
                    split[t] == "train"
                    and n >= minimum
                    and family_size[fam] >= 2
                    and held_in_family[fam] < family_size[fam] - 1
                    and taken < slots
                    and category_total - held_cases - n >= MIN_TRAIN_SHARE * category_total
                ):
                    split[t] = name
                    held_in_family[fam] += 1
                    held_cases += n
                    taken += 1
    return split


def assign_seen_targets(types, split, seed):
    rng = random.Random(seed + 1)
    category_total = collections.Counter()
    train_left = collections.Counter()
    for t, info in types.items():
        n = sum(info["targets"].values())
        category_total[info["category"]] += n
        if split[t] == "train":
            train_left[info["category"]] += n
    seen = {}
    for t in sorted(types):
        info = types[t]
        targets = sorted(info["targets"])
        if split[t] != "train" or len(targets) < MIN_TARGETS:
            continue
        rng.shuffle(targets)
        for k in (2, 1) if len(targets) >= MIN_TARGETS_FOR_TWO else (1,):
            held = targets[: 2 * k]
            n = sum(info["targets"][x] for x in held)
            if (
                train_left[info["category"]] - n
                >= MIN_TRAIN_SHARE * category_total[info["category"]]
            ):
                seen[t] = {"val": targets[:k], "test": targets[k : 2 * k]}
                train_left[info["category"]] -= n
                break
    return seen


def select_heldout(types, split, seed, cap=HELDOUT_CAP):
    """Cap each held-out (U) type at `cap` cases: seeded, round-robin across fault targets.

    Cases not selected are discarded from every stratum (never moved to train). Types with at most `cap`
    cases keep all of them. Returns {type: sorted relative case paths}.
    """
    rng = random.Random(seed + 2)
    selection = {}
    for t in sorted(types):
        if split[t] == "train":
            continue
        by_target = {x: sorted(p) for x, p in sorted(types[t]["paths"].items())}
        if sum(map(len, by_target.values())) <= cap:
            selection[t] = sorted(q for p in by_target.values() for q in p)
            continue
        for p in by_target.values():
            rng.shuffle(p)
        order = sorted(by_target)
        rng.shuffle(order)
        chosen = []
        while len(chosen) < cap:
            for x in order:
                if by_target[x] and len(chosen) < cap:
                    chosen.append(by_target[x].pop())
        selection[t] = sorted(chosen)
    return selection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20261125)
    parser.add_argument(
        "--systems", nargs="+", default=["boutique"], choices=["boutique", "trainticket"]
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    commit = verify_pin(args.benchmark.parent)
    types = collect(args.benchmark, args.systems)
    missing = sorted(set(types) - set(FAMILIES))
    if missing:
        raise SystemExit(f"Family map is missing types: {missing}")
    split = assign_unseen(types, args.seed)
    seen = assign_seen_targets(types, split, args.seed)
    selection = select_heldout(types, split, args.seed)
    table = collections.defaultdict(dict)
    totals = collections.defaultdict(collections.Counter)
    for t, info in sorted(types.items()):
        n = sum(info["targets"].values())
        table[info["category"]][t] = {
            "cases": n,
            "split": split[t],
            "family": FAMILIES[t],
            "tier": "A" if info["category"] in TIER_A else "B",
            "targets": len(info["targets"]),
            "selected": len(selection[t]) if t in selection else n,
        }
        if split[t] != "train":
            totals["U-" + split[t]][info["category"]] += min(n, HELDOUT_CAP)
            continue
        for target, count in info["targets"].items():
            if target in seen.get(t, {}).get("val", []):
                stratum = "S-val"
            elif target in seen.get(t, {}).get("test", []):
                stratum = "S-test"
            else:
                stratum = "train"
            totals[stratum][info["category"]] += count
    out = {
        "revision": "r2.1",
        "seed": args.seed,
        "benchmark_commit": commit,
        "systems": sorted(args.systems),
        "limits": {
            "min_train_share": MIN_TRAIN_SHARE,
            "min_targets_for_two": MIN_TARGETS_FOR_TWO,
            "min_test_cases": MIN_TEST_CASES,
            "min_val_cases": MIN_VAL_CASES,
            "min_targets": MIN_TARGETS,
            "heldout_cap": HELDOUT_CAP,
        },
        "assignment": dict(table),
        "seen_targets": seen,
        "heldout_selection": selection,
        "case_totals": {k: dict(v) for k, v in totals.items()},
    }
    text = json.dumps(out, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text)
    for stratum in ("train", "U-val", "U-test", "S-val", "S-test"):
        print(
            f"{stratum:7s} total={sum(totals[stratum].values()):3d}",
            dict(sorted(totals[stratum].items())),
        )
    for cat, ts in sorted(table.items()):
        print(
            cat,
            "| val:",
            [t for t, i in ts.items() if i["split"] == "val"],
            "| test:",
            [t for t, i in ts.items() if i["split"] == "test"],
        )
    print(
        "S-eligible types:",
        len(seen),
        "of",
        sum(1 for t in split if split[t] == "train"),
        "train types",
    )


if __name__ == "__main__":
    main()
