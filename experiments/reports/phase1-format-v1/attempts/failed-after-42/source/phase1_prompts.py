"""Full-information presentation experiments; no selection, new instructions, or gold."""

import json
from typing import Literal

from logmind.prompts import SYSTEM_PROMPT, messages
from logmind.schemas import PromptInput

Variant = Literal["zero-shot-v1", "grouped-evidence-v1"]
VARIANTS = ("zero-shot-v1", "grouped-evidence-v1")
KINDS = ("metadata", "status", "termination", "event", "log")


def experiment_messages(visible: PromptInput, variant: Variant) -> list[dict[str, str]]:
    if not isinstance(visible, PromptInput):
        raise TypeError("Presentation builders accept PromptInput only, never labeled incidents")
    if variant == "zero-shot-v1":
        return messages(visible)
    if variant != "grouped-evidence-v1":
        raise ValueError(f"Unknown presentation: {variant}")
    groups = {kind: [] for kind in KINDS}
    for observation in visible.observations:
        groups[observation.kind].append(observation.model_dump(exclude={"kind"}))
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": json.dumps(
                {
                    "incident_id": visible.incident_id,
                    "observations_by_kind": groups,
                },
                ensure_ascii=False,
            ),
        },
    ]


def restore_input(prompt: list[dict[str, str]], variant: Variant) -> PromptInput:
    """Audit-only reconstruction proves that each presentation retains all supplied facts."""
    content = json.loads(prompt[1]["content"])
    if variant == "zero-shot-v1":
        return PromptInput.model_validate(content)
    if variant != "grouped-evidence-v1":
        raise ValueError(f"Unknown presentation: {variant}")
    return PromptInput.model_validate(
        {
            "incident_id": content["incident_id"],
            "observations": [
                {**row, "kind": kind}
                for kind, rows in content["observations_by_kind"].items()
                for row in rows
            ],
        }
    )
