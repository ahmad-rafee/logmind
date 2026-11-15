"""Conservative application screen for category evidence, separate from model output.

This is not a factual-claim verifier. Passing establishes only a minimum category
signal among cited, target-matched observations. Deeper explanations need review.
"""

import hashlib
import json
from pathlib import Path

from logmind import rules
from logmind.schemas import Observation, PredictionRecord, PromptInput

VERSION = "category-evidence-v1"
SOURCE_SHA256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
RULES_SHA256 = hashlib.sha256(Path(rules.__file__).read_bytes()).hexdigest()
REQUIREMENTS = {
    "container_crash": "a matching unsuccessful termination and application-error log",
    "oom_killed": "an explicit OOMKilled termination for the selected attempt",
    "image_pull_failure": "a matching image-pull failure event or current image-pull waiting state",
    "probe_failure": "a matching failed readiness, liveness, or startup probe event",
    "missing_config": "a matching missing required ConfigMap/Secret object or key event",
    "scheduling_failure": "a matching FailedScheduling event for the selected pod",
}


def digest(value) -> str:
    return hashlib.sha256(value.model_dump_json().encode()).hexdigest()


def historical(observation: Observation) -> bool:
    details = observation.details
    return details.get("historical") is True or str(details.get("source", "")).startswith(
        "historical_"
    )


def attempt(observation: Observation):
    details = observation.details
    value = details.get("attempt", details.get("pull_attempt"))
    return value if type(value) is int else None


def target_for(visible: PromptInput) -> dict | None:
    candidates = [o for o in visible.observations if not historical(o)]
    explicit = [
        o
        for o in candidates
        if o.kind == "metadata" and "target_selection" in str(o.details.get("source", ""))
    ]
    metadata = explicit or [o for o in candidates if o.kind == "metadata"] or candidates
    target = {}
    for field in ("namespace", "pod", "container"):
        values = {o.details[field] for o in metadata if isinstance(o.details.get(field), str)}
        if len(values) > 1:
            return None
        target[field] = next(iter(values), None)
    if not target["container"]:
        return None
    attempts = {attempt(o) for o in metadata if attempt(o) is not None}
    if not attempts:
        attempts = {
            attempt(o)
            for o in candidates
            if o.kind == "status"
            and o.details.get("container") == target["container"]
            and attempt(o) is not None
        }
    if len(attempts) > 1:
        return None
    target["attempt"] = next(iter(attempts), None)
    return target


def matches(observation: Observation, target: dict, *, pod_event=False) -> bool:
    details = observation.details
    if historical(observation):
        return False
    if any(target.get(k) and details.get(k) != target[k] for k in ("namespace", "pod")):
        return False
    if pod_event and observation.kind == "event" and details.get("container") is None:
        return bool(target["namespace"] and target["pod"])
    if details.get("container") != target["container"]:
        return False
    return attempt(observation) == target["attempt"]


def status_fields(observation: Observation) -> dict:
    fields = dict(observation.details)
    if observation.kind == "status":
        try:
            value = json.loads(observation.text)
            if isinstance(value, dict):
                # Collector's JSON status is evidence, not a model-generated interpretation.
                for key in ("phase", "ready", "state"):
                    if key in value:
                        fields[key] = value[key]
        except ValueError:
            pass
    return fields


def normalize(observation: Observation) -> Observation:
    fields = status_fields(observation)
    if observation.kind == "event":
        try:
            value = json.loads(observation.text)
            if isinstance(value, dict) and isinstance(value.get("reason"), str):
                fields["reason"] = value["reason"]
        except ValueError:
            pass
    state = fields.get("state", {})
    if observation.kind == "status" and isinstance(state, dict):
        terminated = state.get("terminated")
        if isinstance(terminated, dict):
            return observation.model_copy(
                update={
                    "kind": "termination",
                    "details": {
                        **fields,
                        "reason": terminated.get("reason"),
                        "exit_code": terminated.get("exitCode"),
                    },
                }
            )
        waiting = state.get("waiting", {})
        reason = waiting.get("reason") if isinstance(waiting, dict) else None
        if reason in {"ErrImagePull", "ImagePullBackOff"}:
            return observation.model_copy(
                update={
                    "kind": "event",
                    "text": "Failed to pull image: " + reason,
                    "details": fields,
                }
            )
    return observation.model_copy(update={"details": fields})


def assess(visible: PromptInput, record: PredictionRecord) -> dict:
    result = {
        "incident_id": visible.incident_id,
        "version": VERSION,
        "checker_sha256": SOURCE_SHA256,
        "rules_sha256": RULES_SHA256,
        "input_sha256": digest(visible),
        "record_sha256": digest(record),
        "status": "not_evaluated",
        "reasons": [],
        "supporting_evidence_ids": [],
        "scope": "minimum_category_evidence_only",
    }
    if (
        record.parse_errors
        or record.schema_errors
        or record.reference_errors
        or not record.prediction
    ):
        result["reasons"] = ["Output must pass JSON, schema, and reference validation first."]
        return result
    prediction = record.prediction
    if prediction.category == "insufficient_evidence":
        result.update(status="abstained", reasons=["The model abstained; no failure was accepted."])
        return result
    result["status"] = "unsupported"
    target = target_for(visible)
    if target is None:
        result["reasons"] = ["A single target container and attempt are not established."]
        return result
    selected_status = [o for o in visible.observations if o.kind == "status" and matches(o, target)]
    for observation in selected_status:
        fields = status_fields(observation)
        state = fields.get("state", {})
        running = isinstance(state, dict) and isinstance(state.get("running"), dict)
        if (
            prediction.category == "scheduling_failure"
            and fields.get("phase") == "Running"
            or running
            and prediction.category in {"container_crash", "oom_killed", "image_pull_failure"}
        ):
            result["reasons"] = [
                f"{observation.id}: the selected current state is Running; it contradicts "
                f"the claimed current {prediction.category}. "
                "This does not establish overall health."
            ]
            return result
    cited = [
        normalize(o)
        for o in visible.observations
        if o.id in prediction.evidence_ids
        and matches(o, target, pod_event=prediction.category == "scheduling_failure")
    ]
    if cited:
        candidate = rules.predict(PromptInput(incident_id=visible.incident_id, observations=cited))
        if candidate.category == prediction.category:
            result.update(
                status="minimum_evidence_present",
                supporting_evidence_ids=candidate.evidence_ids,
                reasons=[
                    "Minimum category evidence is present in target-matched citations. "
                    "Deeper causes, all factual claims, and suggested checks need review."
                ],
            )
            return result
    result["reasons"] = [
        f"The cited observations do not establish {REQUIREMENTS[prediction.category]} "
        "for the selected target. Historical, unrelated, and unscoped evidence "
        "cannot establish this current failure."
    ]
    return result
