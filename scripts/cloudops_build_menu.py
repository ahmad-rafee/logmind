"""Build the root-cause label menu (data/cloudops/root_cause_menu.json) for definition-grounded diagnosis.

Entries come from Cloud-OpsBench fault_knowledge/*.yaml `general_description` (first sentence only, so
entries have comparable length; trigger commands and injection details are never used). The eight
code_* types have no knowledge file; their descriptions are written here from the type names and are
flagged `source: authored`. The menu lists every type, including held-out ones, by design.
"""

import argparse
import json
import re
from pathlib import Path

import yaml

ALIASES = {  # knowledge file stem -> root_cause label
    "cordoned_nodes": "node_cordon_mismatch",
    "insufficient_cpu": "cpu_capacity_mismatch",
    "insufficient_memory": "memory_capacity_mismatch",
    "missing_image_pull_secrets": "missing_image_pull_secret",
    "node_network_loss": "node_network_packet_loss",
    "oom_killed": "container_memory_limit_too_low",
    "pv_accessmodes_mismatch": "pvc_access_mode_mismatch",
    "pvc_storageclass_mismatch": "pvc_storage_class_mismatch",
    "service_env_var_addr_mismatch": "service_env_var_address_mismatch",
}
AUTHORED = {
    "code_artificial_delay": "Application code adds an artificial delay to a request path, increasing latency.",
    "code_busy_loop": "Application code contains a busy loop that saturates CPU.",
    "code_excessive_file_reads": "Application code performs excessive file reads, causing heavy disk read activity.",
    "code_excessive_file_writes": "Application code performs excessive file writes, causing heavy disk write activity.",
    "code_memory_leak": "Application code leaks memory so usage grows over time.",
    "code_missing_parameter": "Application code omits a required parameter in a call, causing request errors.",
    "code_wrong_argument_order": "Application code passes arguments in the wrong order, producing wrong results or errors.",
    "code_wrong_return": "Application code returns a wrong value from a business function.",
}


def first_sentence(text: str) -> str:
    text = " ".join(str(text).split())
    return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--output", type=Path, default=Path("data/cloudops/root_cause_menu.json"))
    args = parser.parse_args()
    assignment = json.loads(args.assignment.read_bytes())["assignment"]
    menu = {}
    for category, types in assignment.items():
        for t in types:
            menu[t] = {"category": category, "description": None, "source": None}
    for path in sorted(args.knowledge.glob("*.yaml")):
        label = ALIASES.get(path.stem, path.stem)
        if label in menu:
            data = yaml.safe_load(path.read_bytes())
            menu[label].update(
                description=first_sentence(data["general_description"]),
                source=f"fault_knowledge/{path.name}",
            )
    for t, text in AUTHORED.items():
        menu[t].update(description=text, source="authored")
    missing = [t for t, v in menu.items() if not v["description"]]
    if missing:
        raise SystemExit(f"No description for: {missing}")
    args.output.write_text(json.dumps(menu, indent=1, sort_keys=True) + "\n")
    print(
        len(menu),
        "menu entries;",
        sum(v["source"] == "authored" for v in menu.values()),
        "authored",
    )


if __name__ == "__main__":
    main()
