import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows cmd.exe command discovery")
def test_pytest_command_without_scripts_on_path() -> None:
    root = Path(__file__).resolve().parents[1]
    system32 = Path(os.environ["SystemRoot"]) / "System32"
    # Some Windows runners only search explicitly listed directories.
    env = {**os.environ, "PATH": os.pathsep.join([str(root), sys.base_prefix, str(system32)])}
    command = [str(system32 / "cmd.exe"), "/d", "/c", "pytest"]
    version = subprocess.run(  # noqa: S603
        [*command, "--version"], cwd=root, env=env, capture_output=True, text=True, check=False
    )
    assert version.returncode == 0, version.stderr
    assert version.stdout.startswith("pytest ")

    invalid = subprocess.run(  # noqa: S603
        [*command, "--invalid-gate-option"], cwd=root, env=env, capture_output=True, text=True, check=False
    )
    assert invalid.returncode == pytest.ExitCode.USAGE_ERROR
