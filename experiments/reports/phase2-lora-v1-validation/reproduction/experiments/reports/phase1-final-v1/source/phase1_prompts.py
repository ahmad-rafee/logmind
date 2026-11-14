"""Full and selected presentations with identical instructions; no gold inputs."""

import json
from typing import Literal

from logmind.context_selection import SelectorConfig, select_context
from logmind.prompts import SYSTEM_PROMPT, messages
from logmind.schemas import PromptInput

Variant = Literal[
    "zero-shot-v1",
    "grouped-evidence-v1",
    "selected-zero-shot-v1",
    "selected-grouped-evidence-v1",
    "selected-v2-zero-shot-v1",
    "selected-v2-grouped-evidence-v1",
]
VARIANTS = ("zero-shot-v1", "grouped-evidence-v1")
CONTEXT_VARIANTS = (*VARIANTS, "selected-zero-shot-v1", "selected-grouped-evidence-v1")
CONTEXT_V2_VARIANTS = (*VARIANTS, "selected-v2-zero-shot-v1", "selected-v2-grouped-evidence-v1")
KINDS = ("metadata", "status", "termination", "event", "log")


def selector_config(variant: Variant) -> SelectorConfig:
    return SelectorConfig(
        version="context-v2" if variant.startswith("selected-v2-") else "context-v1"
    )


def presentation_input(visible: PromptInput, variant: Variant) -> tuple[PromptInput, str]:
    if not isinstance(visible, PromptInput):
        raise TypeError("Presentation builders accept PromptInput only, never labeled incidents")
    if variant not in (*CONTEXT_VARIANTS, *CONTEXT_V2_VARIANTS):
        raise ValueError(f"Unknown presentation: {variant}")
    if variant.startswith("selected-"):
        prefix = "selected-v2-" if variant.startswith("selected-v2-") else "selected-"
        return select_context(visible, selector_config(variant)).visible, variant.removeprefix(
            prefix
        )
    return visible, variant


def experiment_messages(visible: PromptInput, variant: Variant) -> list[dict[str, str]]:
    visible, variant = presentation_input(visible, variant)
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
    variant = variant.removeprefix("selected-v2-").removeprefix("selected-")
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
