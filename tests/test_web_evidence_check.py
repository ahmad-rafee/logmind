"""Application screening must not turn valid JSON into unsupported acceptance."""

import json

import pytest

from logmind.evaluation import parse_response
from logmind.schemas import Observation, Prediction, PromptInput, RunManifest
from logmind.web.evidence_check import assess

TARGET = {"namespace": "demo", "pod": "api-pod", "container": "api", "attempt": 3}


def observation(identifier, kind, text, **details):
    return Observation(id=identifier, kind=kind, text=text, details={**TARGET, **details})


def snapshot(*observations):
    return PromptInput(
        incident_id="live-test",
        observations=[
            observation("target", "metadata", "Selected api attempt 3.", source="target_selection"),
            *observations,
        ],
    )


def response(visible, category, citations=None):
    prediction = Prediction(
        incident_id=visible.incident_id,
        category=category,
        root_cause="Model claim.",
        explanation="Model explanation.",
        evidence_ids=citations or [o.id for o in visible.observations],
        recommended_checks=["Inspect supplied evidence."],
        uncertain=category == "insufficient_evidence",
    )
    run = RunManifest(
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
    return parse_response(prediction.model_dump_json(), visible, run, 0)


@pytest.mark.parametrize(
    "category", ["container_crash", "oom_killed", "image_pull_failure", "scheduling_failure"]
)
def test_running_ready_snapshot_does_not_support_invented_failure(category):
    visible = snapshot(
        observation(
            "status",
            "status",
            json.dumps(
                {
                    "phase": "Running",
                    "ready": True,
                    "state": {"running": {"startedAt": "2026-11-15T10:00:00Z"}},
                }
            ),
        ),
        observation("logs", "log", "INFO nginx entered RUNNING state; ready to handle connections"),
    )
    record = response(visible, category, ["logs", "target"])
    before = record.model_dump_json()
    result = assess(visible, record)
    assert result["status"] == "unsupported"
    assert "Running" in result["reasons"][0]
    assert record.model_dump_json() == before


@pytest.mark.parametrize(
    ("category", "signals"),
    [
        (
            "container_crash",
            [
                ("termination", "Exited", {"exit_code": 1}),
                ("log", "FATAL application startup failed", {}),
            ],
        ),
        ("oom_killed", [("termination", "Terminated OOMKilled", {"reason": "OOMKilled"})]),
        ("image_pull_failure", [("event", "Failed to pull image demo:tag: unauthorized", {})]),
        ("probe_failure", [("event", "Readiness probe failed: HTTP statuscode: 503", {})]),
        ("missing_config", [("event", 'ConfigMap "settings" not found', {})]),
        ("scheduling_failure", [("event", "Insufficient memory", {"reason": "FailedScheduling"})]),
    ],
)
def test_minimum_real_failure_signals_remain_visible(category, signals):
    visible = snapshot(
        *(
            observation(f"signal-{i}", kind, text, **details)
            for i, (kind, text, details) in enumerate(signals)
        )
    )
    result = assess(visible, response(visible, category))
    assert result["status"] == "minimum_evidence_present"
    assert result["supporting_evidence_ids"]
    assert "need review" in result["reasons"][0]


@pytest.mark.parametrize(
    "scope",
    [
        {"historical": True},
        {"source": "historical_termination"},
        {"attempt": 2},
        {"container": "worker"},
        {"pod": "another-pod"},
        {"namespace": "another-namespace"},
        {"container": None, "attempt": None},
    ],
)
def test_unrelated_or_historical_evidence_cannot_establish_current_failure(scope):
    visible = snapshot(observation("term", "termination", "OOMKilled", reason="OOMKilled", **scope))
    assert assess(visible, response(visible, "oom_killed"))["status"] == "unsupported"


@pytest.mark.parametrize("kind", ["termination", "log"])
def test_exit_or_error_log_alone_does_not_establish_crash(kind):
    visible = snapshot(observation("signal", kind, "FATAL application error", exit_code=1))
    assert assess(visible, response(visible, "container_crash"))["status"] == "unsupported"


def test_uncited_failure_signal_does_not_validate_unrelated_citation():
    visible = snapshot(observation("term", "termination", "OOMKilled", reason="OOMKilled"))
    assert assess(visible, response(visible, "oom_killed", ["target"]))["status"] == "unsupported"


def test_current_nested_oom_state_supports_category():
    visible = snapshot(
        observation(
            "status",
            "status",
            json.dumps(
                {
                    "phase": "Failed",
                    "ready": False,
                    "state": {"terminated": {"reason": "OOMKilled", "exitCode": 137}},
                }
            ),
        )
    )
    assert assess(visible, response(visible, "oom_killed"))["status"] == "minimum_evidence_present"


def test_ambiguity_invalid_json_and_abstention_remain_explicit():
    visible = snapshot(
        observation(
            "other",
            "metadata",
            "Another selected target",
            container="worker",
            source="target_selection",
        )
    )
    assert assess(visible, response(visible, "container_crash"))["status"] == "unsupported"
    assert assess(visible, response(visible, "insufficient_evidence"))["status"] == "abstained"
    record = response(visible, "container_crash")
    record.prediction = None
    record.parse_errors = ["invalid JSON"]
    assert assess(visible, record)["status"] == "not_evaluated"
