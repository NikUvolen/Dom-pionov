"""Shell tests use an explicit Docker fixture; no production command is faked."""

import os
import subprocess
from pathlib import Path


def test_backup_checksums_survive_moving_offsite(tmp_path):
    commands = tmp_path / "fixture-bin"
    commands.mkdir()
    docker = commands / "docker"
    docker.write_text('#!/bin/sh\nprintf "explicit fixture backup data"\n')
    docker.chmod(0o755)
    original = tmp_path / "original"
    subprocess.run(
        ["bash", str(Path("scripts/backup.sh").resolve()), str(original)],
        env={**os.environ, "PATH": str(commands) + ":" + os.environ["PATH"]},
        check=True,
        capture_output=True,
    )
    moved = tmp_path / "offsite"
    original.rename(moved)
    result = subprocess.run(
        ["shasum", "-a", "256", "-c", "SHA256SUMS"],
        cwd=moved,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
