import json
import shutil
from pathlib import Path

import pytest

from logmind.training_plan import PINNED_FILES, create_plan, select_checkpoint, verify_plan

PROJECT = Path(__file__).resolve().parents[1]


def test_selection_uses_full_denominator_validity_then_earliest_epoch():
    def metrics(correct, valid):
        return {"n": 50, "correct": correct, "valid_outputs": valid, "accuracy": correct / 50}

    assert select_checkpoint({1: metrics(20, 45), 2: metrics(21, 44), 3: metrics(20, 46)}) == 2
    assert select_checkpoint({1: metrics(21, 44), 2: metrics(21, 45), 3: metrics(21, 45)}) == 2
    assert select_checkpoint({1: metrics(21, 45), 2: metrics(21, 45), 3: metrics(21, 45)}) == 1
    with pytest.raises(ValueError, match="all three"):
        select_checkpoint({1: metrics(20, 45)})
    with pytest.raises(ValueError, match="all 50"):
        select_checkpoint({1: dict(metrics(20, 45), n=45), 2: metrics(21, 45), 3: metrics(21, 45)})
    with pytest.raises(ValueError, match="Invalid full-denominator"):
        select_checkpoint({1: metrics(20, 19), 2: metrics(21, 45), 3: metrics(21, 45)})


def test_plan_pins_approved_targets_protocol_and_sources_and_rejects_tampering(tmp_path):
    project = tmp_path / "checkout"
    project.mkdir()
    for name in PINNED_FILES:
        destination = project / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PROJECT / name, destination)
    (project / "data").symlink_to(PROJECT / "data", target_is_directory=True)
    (project / "experiments/reports").symlink_to(
        PROJECT / "experiments/reports", target_is_directory=True
    )
    path = tmp_path / "plan.json"
    plan = create_plan(project, path)
    assert verify_plan(project, path) == plan
    assert plan["expected_total_optimizer_steps"] == 39
    assert len(plan["benchmark_incident_ids"]) == 8
    assert plan["settings"]["max_new_tokens"] == 512
    with pytest.raises(ValueError, match="already exists"):
        create_plan(project, path)
    plan["settings"]["epochs"] = 4
    path.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="Unknown or changed"):
        verify_plan(project, path)
    plan["settings"]["epochs"] = 3
    path.write_text(json.dumps(plan))
    (project / "src/logmind/training_targets.py").write_text("changed")
    with pytest.raises(ValueError, match="Pinned preparation file changed"):
        verify_plan(project, path)
