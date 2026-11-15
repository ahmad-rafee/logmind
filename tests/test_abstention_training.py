"""V2 selection must balance failure retention and abstention without hiding invalids."""

import json
from pathlib import Path

import pytest

from logmind.abstention_data import baseline, target
from logmind.abstention_training import (
    create_lock,
    encode,
    select_checkpoint,
    summarize,
    verify_lock,
)
from logmind.evaluation import parse_response
from logmind.schemas import RunManifest

ROOT = Path(__file__).resolve().parents[1]


def metric(failure, abstention, valid=36):
    return {
        "n": 36,
        "failure_n": 18,
        "abstention_n": 18,
        "failure_correct": failure,
        "abstention_correct": abstention,
        "correct": failure + abstention,
        "valid": valid,
    }


def test_balanced_selection_rejects_always_abstain_and_uses_declared_ties():
    assert select_checkpoint({1: metric(0, 18), 2: metric(14, 13), 3: metric(18, 2)}) == 2
    assert select_checkpoint({1: metric(13, 13, 34), 2: metric(13, 13), 3: metric(13, 13)}) == 2
    with pytest.raises(ValueError, match="All three"):
        select_checkpoint({1: metric(18, 18)})
    with pytest.raises(ValueError, match="denominator"):
        select_checkpoint({1: metric(18, 18), 2: {**metric(18, 18), "n": 35}, 3: metric(1, 1)})


def run_manifest():
    return RunManifest(
        run_id="test",
        backend_id="test",
        revision="test",
        tokenizer_revision=None,
        prompt_version="test",
        decoding_settings={},
        seed=0,
        dataset_sha256="0" * 64,
        environment={},
    )


def test_invalid_and_uncertain_false_answers_do_not_count_as_abstentions():
    rows = [baseline("train", "running_service", 42), baseline("train", "completed_job", 42)]
    good = parse_response(
        target(rows[0]).model_dump_json(), rows[0].to_prompt_input(), run_manifest(), 0
    )
    bad = parse_response("invalid", rows[1].to_prompt_input(), run_manifest(), 0)
    result = summarize(rows, [good, bad])
    assert result["abstention_correct"] == 1 and result["normal_invalid"] == 1
    assert result["normal_false_failure_claims"] == 0 and result["n"] == 2
    changed = target(rows[0]).model_copy(update={"uncertain": False})
    wrong = parse_response(changed.model_dump_json(), rows[0].to_prompt_input(), run_manifest(), 0)
    assert summarize(rows, [wrong, bad])["abstention_correct"] == 0
    with pytest.raises(ValueError, match="denominator"):
        summarize(rows, [good])
    good.prediction = changed
    with pytest.raises(ValueError, match="authoritative raw"):
        summarize(rows, [good, bad])


def test_training_encoder_cannot_consume_validation_gold():
    class Tokenizer:
        eos_token_id = 0

        def apply_chat_template(self, messages, **kwargs):
            assert set(json.loads(messages[1]["content"])) == {"incident_id", "observations"}
            return "prompt"

        def encode(self, text, **kwargs):
            return [1, 2, 3]

    row = baseline("train", "running_service", 42)
    example = encode(row, Tokenizer())
    assert example["split"] == "train" and example["input_ids"][-1] == 0
    with pytest.raises(ValueError, match="restricted to train"):
        encode(baseline("validation", "running_service", 42), Tokenizer())


def test_execution_lock_rejects_edited_policy_before_model_loading(tmp_path):
    pytest.importorskip("peft")
    if not (ROOT / "experiments/runs/phase2-final-v1/adapter/adapter_model.safetensors").exists():
        pytest.skip("Retained local original adapter required for experiment-lock integration")
    path = tmp_path / "lock.json"
    lock = create_lock(ROOT, path)
    assert verify_lock(ROOT, path) == lock
    with pytest.raises(ValueError, match="already exists"):
        create_lock(ROOT, path)
    lock["policy"]["updates"] = 40
    path.write_text(json.dumps(lock))
    with pytest.raises(ValueError, match="policy/runtime"):
        verify_lock(ROOT, path)
