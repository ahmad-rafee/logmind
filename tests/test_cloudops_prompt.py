import random

from logmind.cloudops_prompt import (
    MAX_MENU,
    MIN_MENU,
    completion,
    evaluation_menu,
    messages,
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


def test_evaluation_menu_is_complete_and_deterministic():
    a, b = evaluation_menu(MENU, "case-1"), evaluation_menu(MENU, "case-1")
    assert a == b and sorted(a) == sorted(MENU) and a != evaluation_menu(MENU, "case-2")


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
