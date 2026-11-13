import hashlib
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from logmind.cli import app
from logmind.evaluation import parse_response
from logmind.jsonl import read_incidents, read_jsonl
from logmind.phase1 import prepare, run_experiment
from logmind.phase1_prompts import VARIANTS, experiment_messages, restore_input
from logmind.phase1_runtime import PresentationModel, PresentationTokenizer
from logmind.prompts import messages
from logmind.schemas import PredictionRecord

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data/frozen/v1"
EXPERIMENT = ROOT / "experiments/configs/phase1-format-v1.json"
MODEL = ROOT / "experiments/configs/qwen3-1.7b-zero-shot-v1.json"


def test_both_presentations_retain_every_supplied_fact_on_development_splits():
    for split in ("train", "validation"):
        for incident in read_incidents(DATASET / f"{split}.jsonl"):
            visible = incident.to_prompt_input()
            for variant in VARIANTS:
                prompt = experiment_messages(visible, variant)
                restored = restore_input(prompt, variant)
                assert {item.id: item for item in restored.observations} == {
                    item.id: item for item in visible.observations
                }
                assert restored.incident_id == visible.incident_id
                assert prompt[0] == messages(visible)[0]
            assert experiment_messages(visible, "zero-shot-v1") == messages(visible)


def test_presentation_does_not_receive_gold_or_change_with_gold(incident):
    with pytest.raises(TypeError, match="PromptInput only"):
        experiment_messages(incident, "zero-shot-v1")
    altered = incident.model_copy(
        update={
            "category": "oom_killed",
            "root_cause": "private label",
            "scenario_id": "private-scenario",
            "expected_actions": ["private action"],
            "evidence": [],
        }
    )
    for variant in VARIANTS:
        original = experiment_messages(incident.to_prompt_input(), variant)
        assert original == experiment_messages(altered.to_prompt_input(), variant)
        assert "private label" not in original[1]["content"]
    with pytest.raises(ValueError):
        experiment_messages(incident.to_prompt_input(), "unknown")


def test_cpu_audit_is_full_validation_and_captures_messages_and_pins(tmp_path):
    plan, inputs = prepare(DATASET, tmp_path / "audit", EXPERIMENT, MODEL)
    assert plan["n"] == len(inputs) == 50
    assert plan["scope"] == "full-validation"
    assert plan["reviewed_hallucination_rate"] is None
    assert (tmp_path / "audit/inputs.jsonl").read_bytes() == (
        DATASET / "validation.jsonl"
    ).read_bytes()
    for variant in VARIANTS:
        assert all(
            row["retained_observations"] == row["observations"] for row in plan["audit"][variant]
        )
        assert all(
            row["retained_gold_excerpts"] == row["gold_evidence"] for row in plan["audit"][variant]
        )
        assert len((tmp_path / "audit" / variant / "messages.jsonl").read_text().splitlines()) == 50
    for name, expected in plan["source_sha256"].items():
        assert (
            hashlib.sha256((tmp_path / "audit/source" / name).read_bytes()).hexdigest() == expected
        )


@pytest.mark.parametrize(
    ("split", "smoke"), [("test", False), ("invalid", False), ("validation", True)]
)
def test_test_split_and_validation_subsampling_are_rejected_before_writes(tmp_path, split, smoke):
    target = tmp_path / "rejected"
    with pytest.raises(ValueError):
        prepare(DATASET, target, EXPERIMENT, MODEL, split, smoke)
    assert not target.exists()


def test_existing_output_and_changed_settings_are_not_overwritten(tmp_path):
    target = tmp_path / "existing"
    target.mkdir()
    (target / "progress.json").write_text("keep this")
    with pytest.raises(ValueError):
        run_experiment(DATASET, target, EXPERIMENT, MODEL)
    assert (target / "progress.json").read_text() == "keep this"
    wrong = tmp_path / "model.json"
    wrong.write_text("{}")
    with pytest.raises(ValueError, match="Model config"):
        prepare(DATASET, tmp_path / "bad", EXPERIMENT, wrong)
    experiment = tmp_path / "experiment.json"
    experiment.write_text("{}")
    with pytest.raises(ValueError, match="Unknown experiment"):
        prepare(DATASET, tmp_path / "bad", experiment, MODEL)


def test_tokenizer_adapter_changes_only_messages_and_restores_on_failure(incident):
    class Tokenizer:
        eos_token_id = 99

        def apply_chat_template(self, chat, **kwargs):
            return chat, kwargs

        def __call__(self, value):
            return value

    original = Tokenizer()
    visible = incident.to_prompt_input()
    adapter = PresentationTokenizer(original, visible, "grouped-evidence-v1")
    chat, kwargs = adapter.apply_chat_template(messages(visible), tokenize=False)
    assert chat == experiment_messages(visible, "grouped-evidence-v1")
    assert kwargs == {"tokenize": False}
    assert adapter("serialized") == "serialized"
    assert adapter.eos_token_id == 99

    class Base:
        tokenizer = original

        def predict(self, *_):
            assert isinstance(self.tokenizer, PresentationTokenizer)
            raise ValueError("inference failed")

    model = PresentationModel.__new__(PresentationModel)
    model.base = Base()
    with pytest.raises(ValueError, match="inference failed"):
        model.predict(visible, None, "grouped-evidence-v1")
    assert model.base.tokenizer is original


def test_paired_runner_keeps_invalid_outputs_full_n_and_alternates_order(tmp_path):
    calls = []

    class FakeModel:
        environment = {"runtime": "fake-no-inference"}

        def __init__(self, config):
            self.config = config

        def predict(self, visible, run, variant):
            calls.append((visible.incident_id, variant))
            return parse_response("not JSON", visible, run, 0.1), {
                "input_tokens": 12,
                "output_tokens": 2,
                "elapsed_seconds": 0.1,
                "inference_error": None,
            }

    output = tmp_path / "paired"
    result = run_experiment(DATASET, output, EXPERIMENT, MODEL, model_factory=FakeModel)
    assert result["n_per_arm"] == 50
    assert len(calls) == 102  # Two discarded train warmups, then full matched validation.
    assert calls[2][1] == VARIANTS[0] and calls[4][1] == VARIANTS[1]
    for variant in VARIANTS:
        actual = result["variants"][variant]
        assert actual["metrics"]["n"] == 50
        assert actual["metrics"]["accuracy"] == 0
        assert actual["metrics"]["reviewed_hallucination_rate"] is None
        records = list(read_jsonl(output / variant / "records.jsonl", PredictionRecord))
        assert len(records) == 50
        assert all(row.raw_response == "not JSON" for row in records)
        assert (output / variant / "predictions-valid-only.jsonl").read_bytes() == b""
        assert records[0].run.prompt_version == variant
    assert json.loads((output / "progress.json").read_text())["status"] == "complete"
    warmup_checksum = hashlib.sha256((output / "warmup-input.jsonl").read_bytes()).hexdigest()
    for variant in VARIANTS:
        warmup = json.loads((output / variant / "discarded-warmup.json").read_text())
        assert warmup["record"]["run"]["dataset_sha256"] == warmup_checksum
        assert warmup["record"]["run"]["environment"]["scope"] == "discarded-warmup"


def test_smoke_is_stratified_train_only_and_frozen_output_is_rejected(tmp_path):
    plan, incidents = prepare(DATASET, tmp_path / "smoke", EXPERIMENT, MODEL, "train", True)
    assert plan["scope"] == "train-smoke"
    assert len(incidents) == 7
    assert len({item.category for item in incidents}) == 7
    with pytest.raises(ValueError, match="frozen data"):
        prepare(DATASET, DATASET / "must-not-write", EXPERIMENT, MODEL)
    assert not (DATASET / "must-not-write").exists()


def test_failed_model_setup_preserves_pre_inference_plan(tmp_path):
    class Broken:
        def __init__(self, config):
            raise RuntimeError("CUDA unavailable")

    output = tmp_path / "failed"
    with pytest.raises(RuntimeError):
        run_experiment(DATASET, output, EXPERIMENT, MODEL, model_factory=Broken)
    assert (output / "plan.json").exists()
    assert json.loads((output / "progress.json").read_text())["status"] == "failed"
    assert not (output / "comparison.json").exists()


def test_cli_cpu_audit_and_explicit_test_rejection(tmp_path):
    runner = CliRunner()
    result = runner.invoke(app, ["phase1-audit", "--output", str(tmp_path / "cli")])
    assert result.exit_code == 0, result.output
    assert "No inference" in result.output
    result = runner.invoke(
        app, ["phase1-run", "--output", str(tmp_path / "test"), "--split", "test"]
    )
    assert result.exit_code == 1
    assert "no test inference" in result.output
