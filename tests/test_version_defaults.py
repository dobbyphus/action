import os
import re
import subprocess
from pathlib import Path

import pytest

ACTION_PATH = Path(__file__).parent.parent


@pytest.mark.parametrize("override", [False, True])
def test_qualified_defaults_and_explicit_overrides(tmp_path, override):
    action = (ACTION_PATH / "action.yaml").read_text()
    readme = (ACTION_PATH / "README.md").read_text()
    defaults = []
    for name in ("opencode_version", "oh_my_opencode_version"):
        match = re.search(rf'\n  {name}:\n(?:    .*\n)*?    default: "([^"]+)"', action)
        assert match is not None
        defaults.append(match[1])
        assert re.fullmatch(r"\d+\.\d+\.\d+", match[1])
        assert f"| `{name}` | `{match[1]}` |" in readme
        assert f"{name.upper()}: ${{{{ inputs.{name} }}}}" in action
    assert defaults[0].startswith("1.")

    versions = ["2.0.0", "5.1.114"] if override else defaults
    output = tmp_path / "output"
    for command in ("gh", "curl"):
        stub = tmp_path / command
        stub.write_text("#!/bin/sh\nexit 99\n")
        stub.chmod(0o755)
    subprocess.run(
        ["bash", str(ACTION_PATH / "scripts/version.sh")],
        env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "GITHUB_OUTPUT": str(output),
            "OPENCODE_VERSION": versions[0],
            "OH_MY_OPENCODE_VERSION": versions[1],
        },
        check=True,
    )
    expected = [f"opencode={versions[0]}"]
    if not override:
        expected.append(f"oh_my_opencode={versions[1]}")
    assert output.read_text().splitlines() == expected
