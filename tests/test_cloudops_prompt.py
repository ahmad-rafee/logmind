import random

import pytest

from logmind.cloudops_prompt import (
    ABSTAIN,
    ABSTAIN_DEFINITION,
    MAX_MENU,
    MIN_MENU,
    completion,
    evaluation_menu,
    messages,
    render_menu,
    training_menu,
)
from logmind.schemas import Observation, PromptInput

MENU = {
    f"type_{i}": {"category": "C", "description": f"Definition of type {i}."} for i in range(40)
}
TRAIN = [f"type_{i}" for i in range(30)]
HELD = [f"type_{i}" for i in range(30, 40)]


def test_training_menus_exclude_heldout_and_include_gold():
    rng = random.Random(0)
    for gold in TRAIN:
        names = training_menu(gold, TRAIN, rng)
        assert gold in names and len(names) == len(set(names))
        assert MIN_MENU <= len(names) <= MAX_MENU
        assert not set(names) & set(HELD)


def test_evaluation_menu_is_one_fixed_order_with_a_reversed_alternative():
    primary, alt = evaluation_menu(MENU), evaluation_menu(MENU, "alt")
    assert primary == evaluation_menu(MENU) and sorted(primary) == sorted(MENU)
    assert alt == primary[::-1] and alt != primary and primary != sorted(MENU)
    with pytest.raises(ValueError):
        evaluation_menu(MENU, "other")


def test_abstain_entry_is_always_last_and_leaks_no_type_name():
    names = ["type_1", "type_2"]
    lines = render_menu(names, MENU).splitlines()
    assert lines[-1].startswith(f"- {ABSTAIN}: ") and len(lines) == 3
    assert not any(t in ABSTAIN_DEFINITION for t in MENU)
    view = PromptInput(
        incident_id="cb-1", observations=[Observation(id="pod-1", kind="status", text="x")]
    )
    prefix = [messages(view, evaluation_menu(MENU), MENU)[1]["content"].split("INCIDENT:")[0]]
    other = PromptInput(
        incident_id="cb-2", observations=[Observation(id="pod-2", kind="status", text="y")]
    )
    assert prefix == [
        messages(other, evaluation_menu(MENU), MENU)[1]["content"].split("INCIDENT:")[0]
    ]


def test_training_menu_without_gold_type_for_abstention_cases():
    names = training_menu(None, TRAIN, random.Random(3))
    assert MIN_MENU <= len(names) <= MAX_MENU and not set(names) & set(HELD)


def test_messages_and_completion_carry_no_labels():
    view = PromptInput(
        incident_id="cb-1", observations=[Observation(id="pod-1", kind="status", text="x")]
    )
    user = messages(view, ["type_1", "type_2"], MENU)[1]["content"]
    assert "type_1: Definition of type 1." in user and "cb-1" in user and "type_3" not in user
    assert (
        completion(view, "type_1")
        == '{"incident_id":"cb-1","root_cause":"type_1","uncertain":false}'
    )
