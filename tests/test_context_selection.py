import json
from pathlib import Path

import pytest

from logmind.context_selection import SelectionResult, SelectorConfig, select_context
from logmind.evaluation import evaluate, parse_response
from logmind.jsonl import read_incidents, read_jsonl
from logmind.phase1 import prepare, run_experiment
from logmind.phase1_prompts import CONTEXT_VARIANTS, experiment_messages, restore_input
from logmind.phase1_runtime import PresentationModel
from logmind.pipeline import evaluate_files
from logmind.schemas import Incident, Observation, Prediction, PromptInput, RunManifest

DATASET = Path("data/frozen/v1")
EXPERIMENT = Path("experiments/configs/phase1-context-v1.json")
MODEL = Path("experiments/configs/qwen3-1.7b-zero-shot-v1.json")


def obs(identifier, text="routine message", kind="log", **details):
    return Observation(id=identifier, kind=kind, text=text, details=details)


def visible(*observations):
    return PromptInput(incident_id="case", observations=list(observations))


def manifest():
    return RunManifest(
        run_id="unit",
        backend_id="unit",
        revision="unit",
        tokenizer_revision=None,
        prompt_version="unit",
        decoding_settings={},
        seed=42,
        dataset_sha256="a" * 64,
        environment={},
    )


def test_anchors_and_conflicting_targets_are_preserved_in_original_order():
    source = visible(
        obs("first", "routine history"),
        obs("target-a", "Selected app", "metadata", container="app", attempt=0),
        obs("term-old", "Completed", "termination", container="app", attempt=0),
        obs("target-b", "Selected sidecar", "metadata", container="sidecar", attempt=3),
        obs("status", "No supplied diagnostics", "status"),
        obs("term-new", "OOMKilled", "termination", container="sidecar", attempt=3),
    )
    result = select_context(source)
    assert [o.id for o in result.visible.observations] == [o.id for o in source.observations]
    assert all(
        o == original
        for o, original in zip(result.visible.observations, source.observations, strict=True)
    )
    result.visible.observations[1].details["container"] = "changed"
    assert source.observations[1].details["container"] == "app"


def test_neighbor_windows_are_bounded_by_container_attempt_and_source():
    logs = [
        obs(
            f"a-{n}",
            "ERROR timeout" if n == 3 else "routine",
            container="a",
            attempt=0,
            source="stdout",
        )
        for n in range(8)
    ]
    unrelated = [
        obs("b", container="b", attempt=0, source="stdout"),
        obs("attempt", container="a", attempt=1, source="stdout"),
        obs("stderr", container="a", attempt=0, source="stderr"),
        obs("unknown", source="stdout"),
    ]
    # Interleave streams: supplied stream order defines adjacency, not list proximity.
    source = visible(logs[0], logs[1], unrelated[0], logs[2], logs[3], *unrelated[1:], *logs[4:])
    result = select_context(source)
    assert [o.id for o in result.visible.observations] == [
        o.id for o in source.observations if o.id != "a-6"
    ]
    assert all(
        "neighbor" not in d.reasons
        for d in result.decisions
        if d.observation_id in {"b", "attempt", "stderr", "unknown"}
    )
    assert not result.fallback
    assert next(d for d in result.decisions if d.observation_id == "a-2").reasons == ["neighbor"]


@pytest.mark.parametrize(
    "item",
    [
        obs("x", "Everything is fine", "event", type="Warning"),
        obs("x", "Everything is fine", "event", reason="FailedScheduling"),
        obs("x", "Everything is fine", "log", severity=" ERROR "),
        obs("x", "ModuleNotFoundError: dependency"),
        obs("x", "Unhandled RuntimeException"),
        obs("x", "No logs supplied for this container"),
        obs("x", "readiness probe failed", "event"),
    ],
)
def test_structured_and_text_signals_survive(item):
    result = select_context(visible(obs("noise"), item), SelectorConfig(neighbors=0))
    assert "x" in [o.id for o in result.visible.observations]
    assert not result.fallback


def test_fallback_preserves_unknown_inputs_and_configuration_is_strict(incident):
    source = visible(obs("routine-1"), obs("routine-2"))
    result = select_context(source)
    assert result.fallback and result.visible == source
    assert all(d.reasons == ["fallback_full_input"] for d in result.decisions)
    with pytest.raises(TypeError, match="PromptInput only"):
        select_context(incident)
    with pytest.raises(ValueError):
        SelectorConfig(neighbors=-1)


def test_development_presentations_preserve_selected_facts_and_system_instructions():
    for split in ("train", "validation"):
        for incident in read_incidents(DATASET / f"{split}.jsonl"):
            original = incident.to_prompt_input()
            result = select_context(original)
            assert {o.id for o in result.visible.observations} <= {
                o.id for o in original.observations
            }
            assert [
                o
                for o in original.observations
                if o.id in {x.id for x in result.visible.observations}
            ] == result.visible.observations
            for variant in CONTEXT_VARIANTS[2:]:
                chat = experiment_messages(original, variant)
                restored = restore_input(chat, variant)
                assert {o.id: o for o in restored.observations} == {
                    o.id: o for o in result.visible.observations
                }
                assert chat[0] == experiment_messages(original, "zero-shot-v1")[0]


def test_selected_runtime_rejects_citations_to_dropped_observations():
    source = visible(
        obs("meta", "target", "metadata"), obs("start"), obs("dropped", "routine"), obs("end")
    )

    class Base:
        tokenizer = object()

        def predict(self, actual, run):
            assert [o.id for o in actual.observations] == ["meta", "start", "end"]
            answer = Prediction(
                incident_id="case",
                category="container_crash",
                root_cause="claim",
                evidence_ids=["dropped"],
                explanation="claim",
                recommended_checks=["Inspect evidence"],
                uncertain=False,
            )
            return parse_response(answer.model_dump_json(), actual, run, 0.1), {"output_tokens": 5}

    model = PresentationModel.__new__(PresentationModel)
    model.base = Base()
    original = model.base.tokenizer
    record, telemetry = model.predict(source, manifest(), "selected-zero-shot-v1")
    assert record.reference_errors and record.raw_response
    assert model.base.tokenizer is original
    assert telemetry["selection_seconds"] >= 0
    assert telemetry["elapsed_seconds"] == record.elapsed_seconds >= 0.1
    selected = select_context(source).visible
    scoring_input = Incident(
        id=selected.incident_id,
        scenario_id="unit",
        split="train",
        source="synthetic",
        category="container_crash",
        root_cause="claim",
        observations=selected.observations,
        evidence=[],
        expected_actions=["Inspect evidence"],
        variant_tags=["unit"],
    )
    assert evaluate([scoring_input], [record])["valid_outputs"] == 0


def test_numeric_diagnostics_and_sparse_cross_stream_context_are_preserved():
    source = visible(
        obs("status", "Snapshot", "status"),
        obs("numeric-start", source="monitor"),
        obs("numeric", "sample", source="monitor", resident_bytes=256, limit_bytes=256),
        obs("numeric-end", source="monitor"),
        obs("stdout", "Running database migration", source="stdout"),
        obs("stderr", "ERROR relation absent", source="stderr"),
    )
    result = select_context(source)
    assert result.visible == source
    assert "structured_diagnostics" in next(
        d.reasons for d in result.decisions if d.observation_id == "numeric"
    )
    assert "stream_boundary" in next(
        d.reasons for d in result.decisions if d.observation_id == "stdout"
    )


def test_gold_changes_do_not_change_selection_or_selected_messages(incident):
    changed = incident.model_copy(
        update={
            "category": "oom_killed",
            "root_cause": "private cause",
            "evidence": [],
            "expected_actions": ["private action"],
            "scenario_id": "private scenario",
        }
    )
    assert select_context(incident.to_prompt_input()) == select_context(changed.to_prompt_input())
    for arm in CONTEXT_VARIANTS[2:]:
        assert experiment_messages(incident.to_prompt_input(), arm) == experiment_messages(
            changed.to_prompt_input(), arm
        )


def test_four_arm_audit_and_runner_capture_visibility_hashes_and_rotation(tmp_path):
    calls = []

    class FakeModel:
        environment = {"runtime": "fake"}

        def __init__(self, config):
            pass

        def predict(self, actual, run, variant):
            calls.append((actual.incident_id, variant))
            return parse_response("not JSON", actual, run, 0.1), {
                "input_tokens": 10,
                "output_tokens": 2,
                "elapsed_seconds": 0.1,
                "inference_error": None,
            }

    output = tmp_path / "context"
    result = run_experiment(DATASET, output, EXPERIMENT, MODEL, model_factory=FakeModel)
    assert len(calls) == 204 and result["n_per_arm"] == 50
    plan = json.loads((output / "plan.json").read_text())
    assert set(plan["audit"]) == set(CONTEXT_VARIANTS)
    for index in range(50):
        actual = [arm for _, arm in calls[4 + index * 4 : 8 + index * 4]]
        offset = index % 4
        assert actual == list(CONTEXT_VARIANTS[offset:] + CONTEXT_VARIANTS[:offset])
    for arm in CONTEXT_VARIANTS:
        path = output / arm
        metrics, _ = evaluate_files(path / "inputs.jsonl", path / "records.jsonl")
        assert metrics == result["variants"][arm]["metrics"]
        assert metrics["n"] == metrics["responses"] == 50
        assert metrics["valid_outputs"] == 0
        assert metrics["reviewed_hallucination_rate"] is None
        if arm.startswith("selected-"):
            assert len(list(read_jsonl(path / "selection.jsonl", SelectionResult))) == 50
    for split, smoke in [("test", False), ("validation", True)]:
        with pytest.raises(ValueError):
            prepare(DATASET, tmp_path / f"rejected-{split}", EXPERIMENT, MODEL, split, smoke)
