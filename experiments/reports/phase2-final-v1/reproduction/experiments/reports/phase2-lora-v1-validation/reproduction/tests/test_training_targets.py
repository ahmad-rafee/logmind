import json
from pathlib import Path

import pytest

from logmind.jsonl import read_incidents
from logmind.schemas import Prediction
from logmind.training_pilot import training_target
from logmind.training_targets import encode_train, summarize_target_reviews, target_v2

PROJECT = Path(__file__).resolve().parents[1]


def test_v2_preserves_every_supervised_fact_and_rejects_nontrain():
    for row in read_incidents(PROJECT / "data/frozen/v1/train.jsonl"):
        original = Prediction.model_validate_json(training_target(row))
        revised = Prediction.model_validate_json(target_v2(row))
        assert original.model_dump(exclude={"explanation"}) == revised.model_dump(
            exclude={"explanation"}
        )
        assert all(e.excerpt in revised.explanation for e in row.evidence)
        assert revised.explanation == "; ".join(
            f"{e.observation_id}: {e.excerpt}" for e in row.evidence
        )
        with pytest.raises(ValueError, match="restricted to train"):
            target_v2(row.model_copy(update={"split": "validation"}))


def test_oversize_answer_fails_instead_of_truncating():
    class Tokenizer:
        eos_token_id = 1

        def apply_chat_template(self, *args, **kwargs):
            return "prompt"

        def encode(self, text, **kwargs):
            return [2] * (1 if text == "prompt" else 512)

    row = read_incidents(PROJECT / "data/frozen/v1/train.jsonl")[0]
    with pytest.raises(ValueError, match="512-token"):
        encode_train(row, Tokenizer())


def test_reviews_require_complete_unchanged_context_and_explicit_approval(tmp_path):
    row = {
        "incident_id": "case-1",
        "scenario_id": "one",
        "target_sha256": "a" * 64,
        "observations": [],
        "target": {},
        "reviewer": None,
        "reviewed_on": None,
        "factual_support": None,
        "checks_read_only": None,
        "approved": None,
        "notes": None,
    }
    (tmp_path / "review-sample.jsonl").write_text(json.dumps(row) + "\n")
    (tmp_path / "targets.jsonl").write_text("{}\n")
    completed = tmp_path / "completed.jsonl"
    completed.write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="Unreviewed"):
        summarize_target_reviews(tmp_path, completed)
    row.update(
        reviewer="agent",
        reviewed_on="2026-11-14",
        factual_support=True,
        checks_read_only=True,
        approved=True,
        notes="Reviewed claims against observations",
    )
    completed.write_text(json.dumps(row) + "\n")
    assert summarize_target_reviews(tmp_path, completed)["reviewed_targets"] == 1
    row["observations"] = [{"changed": True}]
    completed.write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="context or identity changed"):
        summarize_target_reviews(tmp_path, completed)
