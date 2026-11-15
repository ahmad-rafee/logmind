"""Count real chat-template input tokens on CPU; no model weights or generation."""

import importlib.metadata
import json
import statistics
from pathlib import Path

from logmind.local_model import read_config
from logmind.phase1 import save, sha


def measure_tokens(root: Path) -> dict:
    output = root / "token-audit.json"
    if output.exists():
        raise ValueError("Token audit already exists; choose a new prepared run")
    plan = json.loads((root / "plan.json").read_bytes())
    if plan["split"] not in {"train", "validation"}:
        raise ValueError("Token development audits accept train/validation only")
    for name, expected in plan["source_sha256"].items():
        if sha(Path(__file__).with_name(name).read_bytes()) != expected:
            raise ValueError(f"Source changed since preparation: {name}")
    if sha((root / "model-config.json").read_bytes()) != plan["model_config_sha256"]:
        raise ValueError("Model configuration changed since preparation")
    if sha((root / "experiment.json").read_bytes()) != plan["experiment_sha256"]:
        raise ValueError("Experiment configuration changed since preparation")
    if sha((root / "inputs.jsonl").read_bytes()) != plan["inputs_sha256"]:
        raise ValueError("Original input changed since preparation")
    # Verify saved messages against the pre-inference plan before any tokenization.
    messages = {}
    for arm in plan["variants"]:
        rows = [
            json.loads(line) for line in (root / arm / "messages.jsonl").read_text().splitlines()
        ]
        expected = plan["audit"][arm]
        if len(rows) != plan["n"] or len(expected) != plan["n"]:
            raise ValueError("Incomplete message audit")
        for row, audit in zip(rows, expected, strict=True):
            if (
                row["incident_id"] != audit["incident_id"]
                or sha(json.dumps(row["messages"], ensure_ascii=False).encode())
                != audit["messages_sha256"]
            ):
                raise ValueError("Messages changed since preparation")
        messages[arm] = rows
    from transformers import AutoTokenizer

    config = read_config(root / "model-config.json")
    tokenizer = AutoTokenizer.from_pretrained(
        config.model_id,
        revision=config.tokenizer_revision,
        trust_remote_code=False,
        local_files_only=True,
    )
    report = {
        "scope": "input_token_audit_only",
        "split": plan["split"],
        "n": plan["n"],
        "model_weights_loaded": False,
        "inference": False,
        "tokenizer_model_id": config.model_id,
        "tokenizer_revision": config.tokenizer_revision,
        "transformers": importlib.metadata.version("transformers"),
        "experiment_sha256": plan["experiment_sha256"],
        "variants": {},
    }
    for arm, rows in messages.items():
        counts = []
        for row in rows:
            prompt = tokenizer.apply_chat_template(
                row["messages"],
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            count = len(tokenizer(prompt, add_special_tokens=False)["input_ids"])
            counts.append({"incident_id": row["incident_id"], "input_tokens": count})
        values = [row["input_tokens"] for row in counts]
        report["variants"][arm] = {
            "counts": counts,
            "min": min(values),
            "median": statistics.median(values),
            "max": max(values),
            "total": sum(values),
        }
    save(output, report)
    return report
