"""Stratum lookup for the Cloud-OpsBench split assignment (revision r2.1).

Strata: train; U-val/U-test (unseen root-cause types); S-val/S-test (seen types, unseen targets).
Development tooling may only read DEV_STRATA; test strata are reserved for the locked final run.
"""

import json
import subprocess
from pathlib import Path

DEV_STRATA = ("train", "U-val", "S-val")
TEST_STRATA = ("U-test", "S-test")
PINNED_COMMIT = "ec1d4f38b952a4dcb057af094290b4d35128c100"  # Cloud-OpsBench (MIT); not vendored, ~/data/cloudops-bench


def verify_pin(repo: Path) -> str:
    """Return the checkout's HEAD and fail unless it is the pinned Cloud-OpsBench commit."""
    head = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    if head != PINNED_COMMIT:
        raise SystemExit(
            f"Cloud-OpsBench checkout {repo} is at {head}, expected pinned {PINNED_COMMIT}"
        )
    return head


class Assignment:
    def __init__(self, data: dict):
        self.systems = data["systems"]
        self.revision = data["revision"]
        self.types = {t: i for c in data["assignment"].values() for t, i in c.items()}
        self.seen = data["seen_targets"]
        # Held-out (U) cases kept after the cap; any other held-out case is discarded, never reassigned.
        self.selected = {t: set(v) for t, v in data["heldout_selection"].items()}

    @classmethod
    def load(cls, path: Path) -> "Assignment":
        return cls(json.loads(Path(path).read_bytes()))

    def stratum(self, rel_path: str, root_cause: str, fault_object: str) -> str | None:
        """Stratum of a case, or None when the case was discarded by the held-out cap."""
        split = self.types[root_cause]["split"]
        if split != "train":
            return "U-" + split if rel_path in self.selected[root_cause] else None
        held = self.seen.get(root_cause, {})
        if fault_object in held.get("val", []):
            return "S-val"
        if fault_object in held.get("test", []):
            return "S-test"
        return "train"

    def tier(self, root_cause: str) -> str:
        return self.types[root_cause]["tier"]
