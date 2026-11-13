import json
from pathlib import Path

import pytest

from logmind.context_selection import SelectorConfig, non_diagnostic_note, select_context
from logmind.evaluation import parse_response
from logmind.jsonl import read_incidents, read_jsonl
from logmind.phase1 import prepare, run_experiment
from logmind.phase1_prompts import (
    CONTEXT_V2_VARIANTS,
    experiment_messages,
    presentation_input,
    restore_input,
)
from logmind.pipeline import evaluate_files
from logmind.schemas import Observation, PromptInput

CONFIG = SelectorConfig(version="context-v2")
DATASET = Path("data/frozen/v1")
EXPERIMENT = Path("experiments/configs/phase1-context-v2.json")
MODEL = Path("experiments/configs/qwen3-1.7b-zero-shot-v1.json")
NOTES = [
    "The workload documentation lists the owning team as harbor and the handbook edition as 4.",
    "The display preferences specify the sand theme and a French translation catalogue.",
    "The documentation index groups this component under section 12 of the service handbook.",
    "The release notes include a formatting update for the Arabic help pages maintained by meadow.",
    "The supplied workload notes use the slate diagram palette and reference handbook edition 8.",
]


def note(text=NOTES[0]):
    return Observation(
        id="note",
        kind="metadata",
        text="Workload note 1: " + text,
        details={"source": "supplied_workload_notes", "note": text},
    )


def input_with(item):
    return PromptInput(
        incident_id="case",
        observations=[
            item,
            Observation(id="status", kind="status", text="Snapshot supplied."),
        ],
    )


@pytest.mark.parametrize("text", NOTES)
def test_known_documentation_prose_is_dropped_only_in_v2(text):
    original = input_with(note(text))
    assert select_context(original).visible == original
    result = select_context(original, CONFIG)
    assert [o.id for o in result.visible.observations] == ["status"]
    assert result.decisions[0].reasons == ["non_diagnostic_workload_note"]
    assert result.decisions[0].action == "drop"
    assert original.observations[0].text.endswith(text)


@pytest.mark.parametrize(
    "update",
    [
        {"details": {"source": "pod_spec", "note": NOTES[0]}},
        {
            "details": {
                "source": "supplied_workload_notes",
                "note": NOTES[0],
                "container": "api",
                "attempt": 0,
            }
        },
        {
            "details": {
                "source": "supplied_workload_notes",
                "note": NOTES[0],
                "memory_limit_bytes": 1024,
            }
        },
        {"details": {"source": "supplied_workload_notes", "note": NOTES[0], "optional": False}},
        {"details": {"source": "supplied_workload_notes", "note": "Secret required for startup"}},
        {"text": "Workload note 1: " + NOTES[0] + " Error: config missing."},
        {"text": "Workload note 1: " + NOTES[0] + "\nTarget container api."},
        {"text": "Target: " + NOTES[0]},
        {"text": "Workload note 0: " + NOTES[0]},
        {"kind": "event"},
    ],
)
def test_unknown_mismatched_or_diagnostic_metadata_is_preserved(update):
    item = note().model_copy(update=update)
    assert not non_diagnostic_note(item)
    original = input_with(item)
    assert select_context(original, CONFIG).visible == original


def test_failure_word_in_allowed_slot_is_preserved_and_notes_only_fall_back():
    item = note(NOTES[0].replace("harbor", "panic"))
    assert not non_diagnostic_note(item)
    assert select_context(input_with(item), CONFIG).visible == input_with(item)
    original = PromptInput(incident_id="case", observations=[note()])
    result = select_context(original, CONFIG)
    assert result.fallback and result.visible == original
    assert result.decisions[0].reasons == ["fallback_full_input"]


def test_gold_isolation_and_selected_v2_formatting(incident):
    original = incident.model_copy(update={"observations": [*incident.observations, note()]})
    changed = original.model_copy(
        update={
            "category": "oom_killed",
            "root_cause": "private",
            "evidence": [],
            "expected_actions": ["private"],
        }
    )
    selected = select_context(original.to_prompt_input(), CONFIG).visible
    for arm in CONTEXT_V2_VARIANTS[2:]:
        chat = experiment_messages(original.to_prompt_input(), arm)
        assert chat == experiment_messages(changed.to_prompt_input(), arm)
        restored = restore_input(chat, arm)
        assert {o.id: o for o in restored.observations} == {o.id: o for o in selected.observations}
        assert chat[0] == experiment_messages(original.to_prompt_input(), "zero-shot-v1")[0]
    with pytest.raises(TypeError, match="PromptInput only"):
        select_context(original, CONFIG)


def test_train_policy_preserves_all_gold_and_drops_only_documentation_notes():
    dropped = 0
    for incident in read_incidents(DATASET / "train.jsonl"):
        result = select_context(incident.to_prompt_input(), CONFIG)
        kept = {o.id: o for o in result.visible.observations}
        assert all(
            e.observation_id in kept and e.excerpt in kept[e.observation_id].text
            for e in incident.evidence
        )
        assert result.visible.observations == [o for o in incident.observations if o.id in kept]
        for observation in incident.observations:
            if observation.id not in kept:
                assert non_diagnostic_note(observation)
                dropped += 1
    assert dropped > 0


def test_v2_four_arm_runner_captures_selected_context_and_retention(tmp_path):
    class FakeModel:
        environment = {"runtime": "fake"}

        def __init__(self, config):
            pass

        def predict(self, visible, run, variant):
            selected, _ = presentation_input(visible, variant)
            return parse_response("not JSON", selected, run, 0.1), {
                "input_tokens": 10,
                "output_tokens": 2,
                "elapsed_seconds": 0.1,
                "inference_error": None,
            }

    output = tmp_path / "run"
    result = run_experiment(DATASET, output, EXPERIMENT, MODEL, model_factory=FakeModel)
    assert result["n_per_arm"] == 50
    plan = json.loads((output / "plan.json").read_text())
    assert plan["context_selection"]["version"] == "context-v2"
    for arm in CONTEXT_V2_VARIANTS:
        path = output / arm
        metrics, _ = evaluate_files(path / "inputs.jsonl", path / "records.jsonl")
        assert metrics == result["variants"][arm]["metrics"]
        assert metrics["n"] == metrics["responses"] == 50
        if arm.startswith("selected-v2-"):
            from logmind.context_selection import SelectionResult

            selections = list(read_jsonl(path / "selection.jsonl", SelectionResult))
            assert all(item.config.version == "context-v2" for item in selections)
            for item, labeled in zip(
                selections, read_incidents(path / "inputs.jsonl"), strict=True
            ):
                assert labeled.to_prompt_input() == item.visible
            assert result["variants"][arm]["retained_gold_excerpts"] == 166
            assert result["variants"][arm]["retained_observations"] < 659
    with pytest.raises(ValueError):
        prepare(DATASET, tmp_path / "test", EXPERIMENT, MODEL, "test")


def test_token_audit_refuses_changed_messages_before_loading_tokenizer(tmp_path):
    from logmind.phase1_tokens import measure_tokens

    output = tmp_path / "tokens"
    prepare(DATASET, output, EXPERIMENT, MODEL)
    path = output / "selected-v2-zero-shot-v1/messages.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    rows[0]["messages"][1]["content"] = "changed"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    with pytest.raises(ValueError, match="Messages changed"):
        measure_tokens(output)
    assert not (output / "token-audit.json").exists()
    (output / "token-audit.json").write_text("retain")
    with pytest.raises(ValueError, match="already exists"):
        measure_tokens(output)
    assert (output / "token-audit.json").read_text() == "retain"


def test_token_counter_matches_runtime_chat_flags_and_avoids_model_load(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace

    from logmind import phase1_tokens

    output = tmp_path / "tokens"
    prepare(DATASET, output, EXPERIMENT, MODEL)

    class Tokenizer:
        @classmethod
        def from_pretrained(cls, model, **kwargs):
            assert kwargs["local_files_only"] is True
            assert kwargs["trust_remote_code"] is False
            assert len(kwargs["revision"]) == 40
            return cls()

        def apply_chat_template(self, messages, **kwargs):
            assert kwargs == {
                "tokenize": False,
                "add_generation_prompt": True,
                "enable_thinking": False,
            }
            return json.dumps(messages)

        def __call__(self, prompt, **kwargs):
            assert kwargs == {"add_special_tokens": False}
            return {"input_ids": list(range(len(prompt)))}

    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(AutoTokenizer=Tokenizer))
    monkeypatch.setattr(phase1_tokens.importlib.metadata, "version", lambda _: "fake-tokenizer")
    result = phase1_tokens.measure_tokens(output)
    assert result["model_weights_loaded"] is result["inference"] is False
    for arm in CONTEXT_V2_VARIANTS:
        assert len(result["variants"][arm]["counts"]) == 50
    assert (
        result["variants"]["selected-v2-zero-shot-v1"]["total"]
        < result["variants"]["zero-shot-v1"]["total"]
    )


def test_v1_decisions_still_match_both_archived_development_audits():
    from logmind.context_selection import SelectionResult

    for split in ("train", "validation"):
        archived = list(
            read_jsonl(
                Path("experiments/reports/phase1-context-v1/audits") / f"{split}-selection.jsonl",
                SelectionResult,
            )
        )
        incidents = read_incidents(DATASET / f"{split}.jsonl")
        assert [select_context(i.to_prompt_input()) for i in incidents] == archived
