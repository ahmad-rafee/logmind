"""Abstention supplement isolation, faithful supervision, and reproducibility."""

import json
from collections import Counter
from pathlib import Path

import pytest

from logmind.abstention_data import (
    FAILURES,
    NEGATIVE_FAMILIES,
    SPLITS,
    baseline,
    prepare,
    sha,
    target,
    verify,
)
from logmind.jsonl import read_incidents

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def candidate(tmp_path):
    output = tmp_path / "candidate"
    prepare(ROOT, output)
    return output


def test_reproducible_inventory_and_source_protection(candidate, tmp_path):
    other = tmp_path / "repeat"
    prepare(ROOT, other)
    assert {
        str(p.relative_to(candidate)): p.read_bytes() for p in candidate.rglob("*") if p.is_file()
    } == {str(p.relative_to(other)): p.read_bytes() for p in other.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="Output exists"):
        prepare(ROOT, candidate)
    with pytest.raises(ValueError, match="frozen release"):
        prepare(ROOT, ROOT / "data/frozen/forbidden-v2")
    pin = sha((candidate / "manifest.json").read_bytes())
    assert verify(candidate, pin)["records"] == 122
    with pytest.raises(ValueError, match="expected pin"):
        verify(candidate, "0" * 64)
    (candidate / "test.jsonl").write_text("tampered")
    with pytest.raises(ValueError, match="checksum differs"):
        verify(candidate, pin)


def test_splits_replay_and_training_supervision(candidate):
    records = read_incidents(candidate / "incidents.jsonl")
    original = read_incidents(ROOT / "data/frozen/v1/train.jsonl")
    replay = [r for r in original if "baseline" in r.variant_tags]
    assert records[:14] == replay
    assert Counter(r.split for r in records) == {"train": 50, "validation": 36, "test": 36}
    assert len({r.scenario_id for r in records}) == 50
    targets = [
        json.loads(line) for line in (candidate / "train-targets.jsonl").read_text().splitlines()
    ]
    by_id = {r.id: r for r in records}
    assert len(targets) == 50
    assert sum(t["uncertain"] for t in targets) == 20
    for answer in targets:
        row = by_id[answer["incident_id"]]
        assert row.split == "train"
        assert answer == target(row).model_dump()
        assert set(row.to_prompt_input().model_dump()) == {"incident_id", "observations"}
    for split in ("validation", "test"):
        with pytest.raises(ValueError, match="restricted to train"):
            target(next(r for r in records if r.split == split))
        heldout = [r for r in records if r.split == split]
        assert sum(r.category == "insufficient_evidence" for r in heldout) == 18
        assert not set(r.id for r in heldout) & set(r.id for r in original)
        assert not (candidate / f"{split}-targets.jsonl").exists()


@pytest.mark.parametrize("split", SPLITS)
def test_reviewed_snapshot_semantics(split):
    cases = {family: baseline(split, family, 42) for family in (*FAILURES, *NEGATIVE_FAMILIES)}
    for family in NEGATIVE_FAMILIES:
        assert cases[family].category == "insufficient_evidence"
    for family in FAILURES:
        assert cases[family].category == family
    for row in cases.values():
        for item in row.evidence:
            assert item.excerpt in next(
                o.text for o in row.observations if o.id == item.observation_id
            )
    running = next(o for o in cases["running_service"].observations if o.kind == "status")
    assert json.loads(running.text)["state"].get("running")
    assert running.details["ready"] is True
    completed = next(o for o in cases["completed_job"].observations if o.kind == "status")
    assert completed.details["state"]["terminated"]["exitCode"] == 0
    assert completed.details["owner_kind"] == "Job"
    recovered = cases["recovered_attempt"]
    assert next(o for o in recovered.observations if o.kind == "status").details["attempt"] == 1
    historical = next(o for o in recovered.observations if o.kind == "termination")
    assert historical.details["attempt"] == 0 and historical.details["historical"]
    unrelated = cases["unrelated_container"]
    assert unrelated.observations[0].details["containers"] == ["api", "worker"]
    assert (
        next(o for o in unrelated.observations if o.kind == "termination").details["container"]
        == "worker"
    )
    ambiguous = cases["unspecified_target"]
    assert ambiguous.observations[0].details["container"] is None
    assert {o.details["container"] for o in ambiguous.observations[1:]} == {"api", "worker"}
