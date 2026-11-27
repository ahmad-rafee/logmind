import subprocess

import pytest

from logmind.cloudops_split import PINNED_COMMIT, verify_pin


def test_verify_pin_rejects_other_commit(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                    "-q", "--allow-empty", "-m", "x"], check=True)
    with pytest.raises(SystemExit):
        verify_pin(tmp_path)
    assert len(PINNED_COMMIT) == 40
