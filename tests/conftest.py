import shutil
from pathlib import Path

import pytest

from logmind.jsonl import read_incidents
from logmind.schemas import Incident, Prediction


@pytest.fixture
def incident() -> Incident:
    return read_incidents(Path(__file__).parent / "fixtures" / "incident.jsonl")[0]


@pytest.fixture
def prediction(incident: Incident) -> Prediction:
    return Prediction(
        incident_id=incident.id,
        category="missing_config",
        root_cause=incident.root_cause,
        evidence_ids=["event-2"],
        explanation="The FailedMount event identifies the missing ConfigMap.",
        recommended_checks=incident.expected_actions,
        uncertain=False,
    )


@pytest.fixture(scope="session")
def historical_training_project(tmp_path_factory):
    """Keep published preparation pins independent of later web dependencies.

    Tests use writable copies, never edit archives, and retain the real pin checks.
    Only the two dependency files come from the captured training environment;
    runner/worker code is the current code under test.
    """
    pytest.importorskip("peft")
    source = Path(__file__).resolve().parents[1]
    project = tmp_path_factory.mktemp("historical-training")
    for name in ("src", "tests", "data"):
        shutil.copytree(source / name, project / name, ignore=shutil.ignore_patterns("__pycache__"))
    experiments = source / "experiments"
    shutil.copytree(
        experiments,
        project / "experiments",
        ignore=lambda directory, names: {"runs"} if Path(directory) == experiments else set(),
    )
    for name in ("Makefile", "README.md", ".python-version"):
        shutil.copyfile(source / name, project / name)
    captured = source / "experiments/reports/phase2-lora-v1-validation/reproduction"
    for name in ("pyproject.toml", "uv.lock"):
        shutil.copyfile(captured / name, project / name)
    original = "experiments/runs/phase2-lora-v1"
    destination = project / original
    destination.mkdir(parents=True)
    for name in ("selection.json", "execution-lock.json", "targets.jsonl"):
        shutil.copyfile(source / original / name, destination / name)
    shutil.copytree(source / original / "checkpoints/epoch-2", destination / "checkpoints/epoch-2")
    return project
