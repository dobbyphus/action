import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ACTION_PATH = Path(__file__).parent.parent
ACTION_TEXT = (ACTION_PATH / "action.yaml").read_text()


def step_text(name: str) -> str:
    return ACTION_TEXT.split(f"    - name: {name}\n", 1)[1].split("\n    - name:", 1)[0]


def step_env(name: str, inputs: dict[str, str]) -> dict[str, str]:
    """Resolve the input references in the actual composite step environment."""
    result = {}
    for key, expression in re.findall(
        r"^        (\w+): \$\{\{ (.*?) \}\}$", step_text(name), re.MULTILINE
    ):
        if expression.startswith("inputs."):
            result[key] = inputs.get(expression.removeprefix("inputs."), "")
        else:
            result[key] = {
                "github.action_path": str(ACTION_PATH),
                "steps.mode.outputs.value": "agent",
                "steps.vars.outputs.json": "{}",
            }.get(expression, "")
    return result


@pytest.mark.parametrize(
    "replay_token",
    [None, "", "privileged-replay-marker"],
    ids=["omitted", "empty", "separate"],
)
def test_model_process_environment_and_files(tmp_path, replay_token):
    inputs = {
        "github_token": "model-token-marker",
        "auth_json": "{}",
        "prompt": "Reply OK.",
        "format_output": "false",
    }
    if replay_token is not None:
        inputs["replay_token"] = replay_token

    # The privileged input may appear only in the replay step, never in setup,
    # configuration, warmup, prompts or the primary model process.
    for block in ACTION_TEXT.split("\n    - name:")[1:]:
        if not block.startswith(" Replay commits as signed\n"):
            assert "inputs.replay_token" not in block
    replay_env = step_env("Replay commits as signed", inputs)
    assert replay_env["REPLAY_TOKEN"] == (replay_token or "")
    assert replay_env["GH_TOKEN"] == inputs["github_token"]

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    opencode = bin_dir / "opencode"
    opencode.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os\n"
        "from pathlib import Path\n"
        "Path('model-env.json').write_text(json.dumps(dict(os.environ)))\n"
    )
    opencode.chmod(0o755)
    env = {
        "HOME": str(tmp_path / "home"),
        "TMPDIR": str(tmp_path),
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
    }
    for name in ("Configure", "Run agent"):
        subprocess.run(
            ["bash", str(ACTION_PATH / "scripts" / f"{name.split()[0].lower()}.sh")],
            env={**env, **step_env(name, inputs)},
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=True,
        )

    model_env = json.loads((tmp_path / "model-env.json").read_text())
    assert model_env["GITHUB_TOKEN"] == inputs["github_token"]
    assert "REPLAY_TOKEN" not in model_env
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert b"privileged-replay-marker" not in path.read_bytes(), path
