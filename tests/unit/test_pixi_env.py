"""Tests for `runtime/pixi-env.sh`, which prints the prefix pixi installed a script's environment at.

pixi names the prefix only in its log line, so a changed message must fail
loudly, not hand the launch an empty environment.
"""

import os
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "runtime" / "pixi-env.sh"


def _run(tmp_path, pixi_body: str) -> subprocess.CompletedProcess:
    """Run the script with a stand-in `pixi` first on PATH."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    pixi = bin_dir / "pixi"
    pixi.write_text(f"#!/usr/bin/env bash\n{pixi_body}\n")
    pixi.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    return subprocess.run(
        ["bash", str(SCRIPT), "nb.py"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


def test_prints_the_prefix_pixi_names(tmp_path):
    result = _run(
        tmp_path,
        "echo \"The environment for the script was installed at '/e/envs/nb'.\"",
    )
    assert result.returncode == 0
    assert result.stdout == "/e/envs/nb\n"
    assert "installed at" in result.stderr


def test_fails_when_pixi_names_no_prefix(tmp_path):
    result = _run(tmp_path, "echo 'Environment ready.'")
    assert result.returncode == 1
    assert result.stdout == ""
    assert "no environment prefix" in result.stderr


def test_fails_when_pixi_fails(tmp_path):
    result = _run(tmp_path, "echo boom >&2; exit 3")
    assert result.returncode == 1
    assert "boom" in result.stderr
