"""Deterministic observation selection from supplied evidence only; never a diagnosis."""

import json
import re
from collections import defaultdict
from typing import Annotated, Literal

from pydantic import Field

from logmind.schemas import PromptInput, StrictModel, Text

SIGNAL = re.compile(
    r"\b(?:warn(?:ing)?|err(?:or)?|\w+Error|fatal|panic|exception|\w+Exception|"
    r"failed\w*|failure|failing|timeout|timed\s+out|unavailable|unhealthy|"
    r"backoff|crashloopbackoff|oomkilled|errimagepull|imagepullbackoff|"
    r"not\s+found|denied|refused|cannot|couldn['’]?t|missing|"
    r"no\s+(?:logs?|events?|diagnostics?)|diagnostics?\s+(?:absent|not\s+supplied)|"
    r"sigsegv|segmentation\s+fault|traceback|modulenotfounderror)\b",
    re.IGNORECASE,
)
LEVELS = {"warn", "warning", "error", "err", "fatal", "critical", "panic", "alert", "emerg"}
STREAM_FIELDS = ("namespace", "pod", "container", "attempt", "source")
LOG_CONTEXT_FIELDS = {
    *STREAM_FIELDS,
    "timestamp",
    "captured_at",
    "level",
    "severity",
    "message",
    "reason",
}
# Whole-note allowlist for supplied documentation/display prose. Unknown metadata
# remains protected. Keep these patterns versioned here, independent of the generator.
BENIGN_NOTES = re.compile(
    r"(?:The workload documentation lists the owning team as [a-z][a-z0-9_-]* "
    r"and the handbook edition as [1-9][0-9]*\."
    r"|The display preferences specify the [a-z][a-z0-9_-]* theme "
    r"and a [A-Za-z]+ translation catalogue\."
    r"|The documentation index groups this component under section [1-9][0-9]* "
    r"of the service handbook\."
    r"|The release notes include a formatting update for the [A-Za-z]+ help pages "
    r"maintained by [a-z][a-z0-9_-]*\."
    r"|The supplied workload notes use the [a-z][a-z0-9_-]* diagram palette "
    r"and reference handbook edition [1-9][0-9]*\.)"
)


def non_diagnostic_note(observation) -> bool:
    details = observation.details
    note = details.get("note")
    return (
        observation.kind == "metadata"
        and set(details) == {"source", "note"}
        and details.get("source") == "supplied_workload_notes"
        and isinstance(note, str)
        and BENIGN_NOTES.fullmatch(note) is not None
        and re.fullmatch(r"Workload note [1-9][0-9]*: " + re.escape(note), observation.text)
        is not None
        and not SIGNAL.search(observation.text)
    )


class SelectorConfig(StrictModel):
    version: Literal["context-v1", "context-v2"] = "context-v1"
    neighbors: Annotated[int, Field(ge=0, le=5)] = 2


class SelectionDecision(StrictModel):
    observation_id: Text
    action: Literal["keep", "drop"]
    reasons: list[Text]


class SelectionResult(StrictModel):
    visible: PromptInput
    config: SelectorConfig
    decisions: list[SelectionDecision]
    fallback: bool


def select_context(visible: PromptInput, config: SelectorConfig | None = None) -> SelectionResult:
    """Keep anchors/signals, structured logs, stream boundaries and nearby context.

    No target is inferred or filtered. Historical/contradictory signals survive.
    Missing stream fields form an unknown stream; they never match explicit values.
    Adjacency means supplied log order, not inferred timestamps or chronology.
    """
    if not isinstance(visible, PromptInput):
        raise TypeError("Context selection accepts PromptInput only, never labeled incidents")
    config = config or SelectorConfig()
    reasons = [[] for _ in visible.observations]
    streams = defaultdict(list)
    signal_indices = set()
    benign_notes = set()
    for index, observation in enumerate(visible.observations):
        if config.version == "context-v2" and non_diagnostic_note(observation):
            benign_notes.add(index)
        elif observation.kind in {"metadata", "status", "termination"}:
            reasons[index].append(observation.kind)
        details = observation.details
        if any(
            str(details.get(field, "")).strip().casefold() in LEVELS
            for field in ("level", "severity", "type", "event_type")
        ):
            reasons[index].append("warning_or_error_level")
        # Read structured reason/message fields as well as the complete supplied text.
        searchable = " ".join(
            [observation.text, *(str(details.get(key, "")) for key in ("reason", "message"))]
        )
        if SIGNAL.search(searchable):
            reasons[index].append("diagnostic_signal")
        if observation.kind == "log" and details.keys() - LOG_CONTEXT_FIELDS:
            reasons[index].append("structured_diagnostics")
        if observation.kind in {"log", "event"}:
            key = json.dumps(
                {field: details.get(field) for field in STREAM_FIELDS},
                sort_keys=True,
            )
            streams[(observation.kind, key)].append(index)
            if reasons[index]:
                signal_indices.add(index)
    fallback = not any(reasons)
    for stream in streams.values():
        if not fallback:
            for index in {stream[0], stream[-1]}:
                reasons[index].append("stream_boundary")
        for position, index in enumerate(stream):
            if index not in signal_indices:
                continue
            for neighbor in stream[
                max(0, position - config.neighbors) : position + config.neighbors + 1
            ]:
                if neighbor != index and "neighbor" not in reasons[neighbor]:
                    reasons[neighbor].append("neighbor")
    if fallback:
        reasons = [["fallback_full_input"] for _ in visible.observations]
    kept = [
        o.model_copy(deep=True) for o, why in zip(visible.observations, reasons, strict=True) if why
    ]
    return SelectionResult(
        visible=PromptInput(incident_id=visible.incident_id, observations=kept),
        config=config,
        decisions=[
            SelectionDecision(
                observation_id=o.id,
                action="keep" if why else "drop",
                reasons=why
                or [
                    "non_diagnostic_workload_note"
                    if index in benign_notes
                    else "no_anchor_signal_or_neighbor"
                ],
            )
            for index, (o, why) in enumerate(zip(visible.observations, reasons, strict=True))
        ],
        fallback=fallback,
    )
