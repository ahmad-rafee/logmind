"""Versioned train-only supervision audit; review is separate from mechanical checks."""

import json
import shutil
from pathlib import Path

from logmind.freezing import verify_frozen
from logmind.jsonl import read_incidents
from logmind.local_model import read_config
from logmind.phase1 import save, sha
from logmind.phase1_final import DATA_PIN, MODEL_PIN
from logmind.prompts import messages
from logmind.schemas import Prediction
from logmind.training_pilot import training_target

TARGET_VERSION = "gold-excerpts-v2"
MAX_COMPLETION_TOKENS = 512
MAX_SEQUENCE_TOKENS = 8192


def target_v2(incident):
    if incident.split != "train":
        raise ValueError("Supervised targets are restricted to train")
    original = Prediction.model_validate_json(training_target(incident))
    # Root cause remains in its dedicated field; retain every literal gold excerpt.
    explanation = "; ".join(f"{e.observation_id}: {e.excerpt}" for e in incident.evidence)
    target = original.model_copy(update={"explanation": explanation or incident.root_cause})
    target.validate_against(incident.to_prompt_input())
    return target.model_dump_json()


def encode_train(incident, tokenizer):
    target = target_v2(incident)
    prompt = tokenizer.apply_chat_template(
        messages(incident.to_prompt_input()),
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    if tokenizer.eos_token_id is None:
        raise ValueError("Missing native EOS token")
    prompt_ids = tokenizer.encode(prompt, add_special_tokens=False)
    answer_ids = tokenizer.encode(target, add_special_tokens=False) + [tokenizer.eos_token_id]
    if not prompt_ids or not answer_ids:
        raise ValueError("Empty training sequence")
    if len(answer_ids) > MAX_COMPLETION_TOKENS:
        raise ValueError("Supervised completion exceeds the unchanged 512-token generation budget")
    if len(prompt_ids) + len(answer_ids) > MAX_SEQUENCE_TOKENS:
        raise ValueError("Training sequence exceeds 8192 tokens; truncation is forbidden")
    return {
        "incident_id": incident.id,
        "scenario_id": incident.scenario_id,
        "target_version": TARGET_VERSION,
        "target": target,
        "target_sha256": sha(target.encode()),
        "prompt_sha256": sha(prompt.encode()),
        "prompt_tokens": len(prompt_ids),
        "completion_tokens": len(answer_ids),
        "sequence_tokens": len(prompt_ids) + len(answer_ids),
        "input_ids": prompt_ids + answer_ids,
    }


def audit_targets(project: Path, output: Path):
    project, output = project.resolve(), output.resolve()
    if output.exists():
        raise ValueError("Audit output must be a new directory")
    if any(output.is_relative_to(project / p) for p in ("data", "src", "experiments/reports")):
        raise ValueError("Audit output cannot be inside data, source or reports")
    dataset = project / "data/frozen/v1"
    verify_frozen(dataset, DATA_PIN)
    model_path = project / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"
    if sha(model_path.read_bytes()) != MODEL_PIN:
        raise ValueError("Base configuration differs")
    config = read_config(model_path)
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        config.model_id,
        revision=config.tokenizer_revision,
        local_files_only=True,
        trust_remote_code=False,
    )
    incidents = read_incidents(dataset / "train.jsonl")
    encoded, worksheet = [], []
    for incident in incidents:
        row = encode_train(incident, tokenizer)
        original = Prediction.model_validate_json(training_target(incident))
        revised = Prediction.model_validate_json(row["target"])
        assert original.model_dump(exclude={"explanation"}) == revised.model_dump(
            exclude={"explanation"}
        )
        assert all(e.excerpt in revised.explanation for e in incident.evidence)
        row["original_completion_tokens"] = (
            len(tokenizer.encode(original.model_dump_json(), add_special_tokens=False)) + 1
        )
        encoded.append(row)
        worksheet.append(
            {
                "incident_id": incident.id,
                "scenario_id": incident.scenario_id,
                "target_sha256": row["target_sha256"],
                "observations": [o.model_dump() for o in incident.observations],
                "target": revised.model_dump(),
                "reviewer": None,
                "reviewed_on": None,
                "factual_support": None,
                "checks_read_only": None,
                "approved": None,
                "notes": None,
            }
        )
    output.mkdir(parents=True)
    for name, rows in (("targets.jsonl", encoded), ("review-sample.jsonl", worksheet)):
        (output / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    counts = {
        "target_version": TARGET_VERSION,
        "n": len(encoded),
        "scenarios": len({r["scenario_id"] for r in encoded}),
        "max_original_completion_tokens": max(r["original_completion_tokens"] for r in encoded),
        "max_completion_tokens": max(r["completion_tokens"] for r in encoded),
        "max_sequence_tokens": max(r["sequence_tokens"] for r in encoded),
        "all_original_gold_excerpts_retained": True,
        "non_explanation_fields_unchanged": True,
        "input_presentation": "unchanged_full_original_json_zero-shot-v1",
        "completion_budget_including_eos": MAX_COMPLETION_TOKENS,
        "review_status": "pending_separate_complete_review",
        "train_sha256": sha((dataset / "train.jsonl").read_bytes()),
        "dataset_manifest_sha256": DATA_PIN,
        "model_config_sha256": MODEL_PIN,
    }
    save(output / "audit.json", counts)
    snapshot = output / "reproduction"
    for relative in (
        "src/logmind/training_targets.py",
        "src/logmind/training_pilot.py",
        "src/logmind/prompts.py",
        "src/logmind/schemas.py",
        "pyproject.toml",
        "uv.lock",
        "experiments/configs/qwen3-1.7b-zero-shot-v1.json",
        "data/frozen/v1/train.jsonl",
    ):
        destination = snapshot / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(project / relative, destination)
    return counts


def summarize_target_reviews(audit: Path, completed: Path):
    expected = [
        json.loads(line) for line in (audit / "review-sample.jsonl").read_text().splitlines()
    ]
    actual = [json.loads(line) for line in completed.read_text().splitlines()]
    if len(actual) != len(expected) or len({r["incident_id"] for r in actual}) != len(expected):
        raise ValueError("Review must cover every target exactly once")
    by_id = {r["incident_id"]: r for r in actual}
    immutable = ("incident_id", "scenario_id", "target_sha256", "observations", "target")
    for sample in expected:
        row = by_id.get(sample["incident_id"], {})
        if any(row.get(k) != sample[k] for k in immutable):
            raise ValueError("Review target, context or identity changed")
        if any(row.get(k) is not True for k in ("factual_support", "checks_read_only", "approved")):
            raise ValueError("Unreviewed or rejected target; resolve before locking")
        if any(
            not isinstance(row.get(k), str) or not row[k].strip()
            for k in ("reviewer", "reviewed_on", "notes")
        ):
            raise ValueError("Reviewer, date and factual review notes are required")
    return {
        "status": "approved",
        "reviewed_targets": len(actual),
        "reviewers": sorted({r["reviewer"] for r in actual}),
        "review_type": "single_agent_not_independent_human_review",
        "completed_sha256": sha(completed.read_bytes()),
        "targets_sha256": sha((audit / "targets.jsonl").read_bytes()),
    }
