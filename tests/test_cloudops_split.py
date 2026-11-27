import collections
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from logmind.cloudops_split import PINNED_COMMIT, Assignment, verify_pin


def test_verify_pin_rejects_other_commit(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "x",
        ],
        check=True,
    )
    with pytest.raises(SystemExit):
        verify_pin(tmp_path)
    assert len(PINNED_COMMIT) == 40


ROOT = Path(__file__).resolve().parents[1]
ASSIGNMENT = ROOT / "data/cloudops/split_assignment.json"


def load_split_script():
    spec = importlib.util.spec_from_file_location(
        "cloudops_split_script", ROOT / "scripts/cloudops_split.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synthetic_types():
    def make(name, per_target):
        return {
            "category": "C",
            "targets": collections.Counter({t: len(p) for t, p in per_target.items()}),
            "paths": {t: list(p) for t, p in per_target.items()},
        }

    return {
        "big": make(
            "big",
            {
                "a": [f"s/c/{i}" for i in range(15)],
                "b": [f"s/c/b{i}" for i in range(3)],
                "c": [f"s/c/c{i}" for i in range(6)],
            },
        ),
        "small": make("small", {"a": [f"s/c/s{i}" for i in range(5)]}),
        "trainy": make("trainy", {"a": [f"s/c/t{i}" for i in range(40)]}),
    }, {"big": "test", "small": "val", "trainy": "train"}


def test_select_heldout_caps_is_deterministic_and_balanced():
    script = load_split_script()
    types, split = synthetic_types()
    first = script.select_heldout(types, split, seed=1)
    again = script.select_heldout(*(synthetic_types()[0], split), seed=1)
    assert first == again
    assert "trainy" not in first and first["small"] == sorted(
        p for p in types["small"]["paths"]["a"]
    )
    assert len(first["big"]) == 20 and set(first["big"]) <= {
        q for p in types["big"]["paths"].values() for q in p
    }
    per_target = collections.Counter(
        q.split("/")[-1][0] if q.split("/")[-1][0] in "bc" else "a" for q in first["big"]
    )
    assert (
        per_target["b"] == 3 and per_target["c"] == 6 and per_target["a"] == 11
    )  # round-robin drains small targets
    assert first != script.select_heldout(synthetic_types()[0], split, seed=2)


def test_stratum_discards_unselected_heldout_and_leaves_train_and_s_alone():
    data = json.loads(ASSIGNMENT.read_bytes())
    a = Assignment(data)
    held = next(t for t, i in a.types.items() if i["split"] == "test" and i["cases"] > 20)
    kept = sorted(a.selected[held])[0]
    assert a.stratum(kept, held, "any") == "U-test"
    assert a.stratum("boutique/x/does-not-exist", held, "any") is None
    train_type = next(t for t, i in a.types.items() if i["split"] == "train" and t not in a.seen)
    assert a.stratum("boutique/x/1", train_type, "any") == "train"
    seen_type, held_targets = next(iter(a.seen.items()))
    assert a.stratum("p", seen_type, held_targets["val"][0]) == "S-val"
    assert a.stratum("p", seen_type, held_targets["test"][0]) == "S-test"


def test_committed_assignment_matches_the_cap_and_totals():
    data = json.loads(ASSIGNMENT.read_bytes())
    limits = data["limits"]["heldout_cap"]
    sel = data["heldout_selection"]
    held = {
        t: i for c in data["assignment"].values() for t, i in c.items() if i["split"] != "train"
    }
    assert set(sel) == set(held)
    for t, info in held.items():
        assert len(sel[t]) == min(info["cases"], limits) == info["selected"]
        assert len(set(sel[t])) == len(sel[t])
    for split, stratum in (("val", "U-val"), ("test", "U-test")):
        assert sum(len(sel[t]) for t, i in held.items() if i["split"] == split) == sum(
            data["case_totals"][stratum].values()
        )
    assert {k: sum(v.values()) for k, v in data["case_totals"].items()} == {
        "train": 290,
        "U-val": 73,
        "U-test": 122,
        "S-val": 24,
        "S-test": 25,
    }
    assert data["benchmark_commit"] == "ec1d4f38b952a4dcb057af094290b4d35128c100"
