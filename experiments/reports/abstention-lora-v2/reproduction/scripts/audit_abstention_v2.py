"""Offline train-only token audit; loads the pinned tokenizer, never model weights."""

import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path

from logmind.abstention_data import sha, target, verify
from logmind.jsonl import read_incidents
from logmind.local_model import read_config
from logmind.phase1_final import MODEL_PIN
from logmind.prompts import messages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=Path("data/abstention/v2"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Output exists; choose a new audit artifact")
    verify(args.dataset)
    config_path = Path("experiments/configs/qwen3-1.7b-zero-shot-v1.json")
    if sha(config_path.read_bytes()) != MODEL_PIN:
        parser.error("Original model configuration changed")
    config = read_config(config_path)
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        config.model_id,
        revision=config.tokenizer_revision,
        trust_remote_code=False,
        local_files_only=True,
    )
    if tokenizer.eos_token_id is None:
        parser.error("Tokenizer must provide the native EOS token")
    measurements = []
    for incident in read_incidents(args.dataset / "train.jsonl"):
        prompt = tokenizer.apply_chat_template(
            messages(incident.to_prompt_input()),
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        completion = target(incident).model_dump_json()
        prompt_tokens = len(tokenizer.encode(prompt, add_special_tokens=False))
        completion_tokens = len(tokenizer.encode(completion, add_special_tokens=False)) + 1
        if prompt_tokens + completion_tokens > 8192 or completion_tokens > 512:
            raise ValueError(f"Untruncated train sequence exceeds prior bounds: {incident.id}")
        measurements.append(
            {
                "incident_id": incident.id,
                "prompt_tokens": prompt_tokens,
                "completion_plus_eos_tokens": completion_tokens,
                "sequence_tokens": prompt_tokens + completion_tokens,
            }
        )
    output = {
        "scope": "train_only_offline_tokenizer_audit_no_gradients_or_inference",
        "dataset_manifest_sha256": sha((args.dataset / "manifest.json").read_bytes()),
        "model_config_sha256": MODEL_PIN,
        "tokenizer_revision": config.tokenizer_revision,
        "transformers": importlib.metadata.version("transformers"),
        "auditor_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "max_sequence_tokens": max(m["sequence_tokens"] for m in measurements),
        "max_completion_plus_eos_tokens": max(
            m["completion_plus_eos_tokens"] for m in measurements
        ),
        "records": len(measurements),
        "measurements": measurements,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({k: v for k, v in output.items() if k != "measurements"}))


if __name__ == "__main__":
    main()
