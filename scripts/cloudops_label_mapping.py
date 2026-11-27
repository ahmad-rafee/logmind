"""D2 measurement: how much of Cloud-OpsBench Tier A survives a mapping onto the v1 six classes.

Label-only; reads split_assignment.json (which already carries per-root-cause case counts).
Strict mapping = only root causes whose mechanism is the v1 class itself.
Generous mapping additionally assigns borderline application-level causes.
"""

import argparse
import json
from pathlib import Path

STRICT = {
    "image_pull_failure": [
        "incorrect_image_reference",
        "missing_image_pull_secret",
        "image_registry_dns_failure",
    ],
    "probe_failure": [
        "liveness_probe_incorrect_port",
        "liveness_probe_incorrect_protocol",
        "liveness_probe_incorrect_timing",
        "readiness_probe_incorrect_port",
        "readiness_probe_incorrect_protocol",
    ],
    "oom_killed": ["container_memory_limit_too_low"],
    "missing_config": ["missing_secret_binding"],
    "scheduling_failure": [
        "node_selector_mismatch",
        "node_affinity_mismatch",
        "taint_toleration_mismatch",
        "memory_capacity_mismatch",
        "cpu_capacity_mismatch",
        "node_cordon_mismatch",
        "pod_anti_affinity_conflict",
        "pv_binding_occupied",
        "pvc_storage_class_mismatch",
        "pvc_access_mode_mismatch",
        "pvc_capacity_mismatch",
        "pvc_selector_mismatch",
    ],
}
GENEROUS_EXTRA = {
    "missing_config": [
        "missing_service_account",
        "mysql_invalid_credentials",
        "mysql_invalid_port",
        "service_env_var_address_mismatch",
    ],
    "container_crash": [
        "service_sidecar_port_conflict",
        "db_readonly_mode",
        "db_connection_exhaustion",
    ],
}


def evaluate(assignment, mapping):
    tier_a = {t: i for c in assignment.values() for t, i in c.items() if i["tier"] == "A"}
    rev = {t: cls for cls, ts in mapping.items() for t in ts}
    total = sum(i["cases"] for i in tier_a.values())
    kept = sum(tier_a[t]["cases"] for t in rev if t in tier_a)
    per_class = {}
    for cls in (
        "container_crash",
        "oom_killed",
        "image_pull_failure",
        "probe_failure",
        "missing_config",
        "scheduling_failure",
    ):
        types = [t for t, c in rev.items() if c == cls and t in tier_a]
        held = [t for t in types if tier_a[t]["split"] in ("val", "test")]
        per_class[cls] = {
            "types": len(types),
            "cases": sum(tier_a[t]["cases"] for t in types),
            "heldout_types": len(held),
            "heldout": sorted(held),
        }
    return {
        "tier_a_cases": total,
        "kept_cases": kept,
        "kept_fraction": round(kept / total, 3),
        "unmapped_types": sorted(t for t in tier_a if t not in rev),
        "per_class": per_class,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    assignment = json.loads(args.assignment.read_bytes())["assignment"]
    generous = {k: list(v) for k, v in STRICT.items()}
    for cls, ts in GENEROUS_EXTRA.items():
        generous.setdefault(cls, []).extend(ts)
    out = {"strict": evaluate(assignment, STRICT), "generous": evaluate(assignment, generous)}
    text = json.dumps(out, indent=2, sort_keys=True) + "\n"
    if args.output:
        args.output.write_text(text)
    for name, r in out.items():
        print(f"\n{name}: kept {r['kept_cases']}/{r['tier_a_cases']} = {r['kept_fraction']}")
        for cls, v in r["per_class"].items():
            print(
                f"  {cls:20s} types={v['types']:2d} cases={v['cases']:3d} heldout_types={v['heldout_types']} {v['heldout']}"
            )
        print("  unmapped:", r["unmapped_types"])


if __name__ == "__main__":
    main()
