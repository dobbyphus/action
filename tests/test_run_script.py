import json
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

RUN_SCRIPT = Path(__file__).parent.parent / "scripts" / "run.sh"
ACTION_PATH = Path(__file__).parent.parent


class TestRunScript:
    def test_print_logs_dumps_omo_log_file(self):
        log_file = Path(tempfile.gettempdir()) / "oh-my-opencode.log"
        original = log_file.read_text() if log_file.exists() else None

        try:
            log_file.write_text("internal debug line\n")

            with tempfile.TemporaryDirectory() as tmpdir:
                tmppath = Path(tmpdir)
                fake_bin = tmppath / "bin"
                fake_bin.mkdir()

                fake_opencode = fake_bin / "opencode"
                fake_opencode.write_text(
                    "#!/bin/bash\nprintf 'fake opencode %s\\n' \"$*\"\n"
                )
                fake_opencode.chmod(0o755)

                result = subprocess.run(
                    ["bash", str(RUN_SCRIPT)],
                    check=True,
                    capture_output=True,
                    text=True,
                    env={
                        **os.environ,
                        "ACTION_PATH": str(ACTION_PATH),
                        "HOME": str(tmppath / "home"),
                        "PROMPT": "Reply with the single word OK.",
                        "PROMPT_VARS": "{}",
                        "FORMAT_OUTPUT": "false",
                        "OPENCODE_PRINT_LOGS": "true",
                        "PATH": f"{fake_bin}:{os.environ['PATH']}",
                    },
                )

            assert (
                "fake opencode run --print-logs Reply with the single word OK."
                in result.stdout
            )
            assert "internal debug line" in result.stdout
        finally:
            if original is None:
                log_file.unlink(missing_ok=True)
            else:
                log_file.write_text(original)

    def test_runner_debug_enables_print_logs(self):
        log_file = Path(tempfile.gettempdir()) / "oh-my-opencode.log"
        original = log_file.read_text() if log_file.exists() else None

        try:
            log_file.write_text("runner debug line\n")

            with tempfile.TemporaryDirectory() as tmpdir:
                tmppath = Path(tmpdir)
                fake_bin = tmppath / "bin"
                fake_bin.mkdir()

                fake_opencode = fake_bin / "opencode"
                fake_opencode.write_text(
                    "#!/bin/bash\nprintf 'fake opencode %s\\n' \"$*\"\n"
                )
                fake_opencode.chmod(0o755)

                result = subprocess.run(
                    ["bash", str(RUN_SCRIPT)],
                    check=True,
                    capture_output=True,
                    text=True,
                    env={
                        **os.environ,
                        "ACTION_PATH": str(ACTION_PATH),
                        "HOME": str(tmppath / "home"),
                        "PROMPT": "Reply with the single word OK.",
                        "PROMPT_VARS": "{}",
                        "FORMAT_OUTPUT": "false",
                        "RUNNER_DEBUG": "1",
                        "PATH": f"{fake_bin}:{os.environ['PATH']}",
                    },
                )

            assert (
                "fake opencode run --print-logs Reply with the single word OK."
                in result.stdout
            )
            assert "runner debug line" in result.stdout
        finally:
            if original is None:
                log_file.unlink(missing_ok=True)
            else:
                log_file.write_text(original)

    @pytest.mark.parametrize(
        ("omo_filename", "plugin", "stale_filename"),
        [
            ("oh-my-openagent.json", "oh-my-openagent@4.19.1", None),
            ("oh-my-opencode.json", "oh-my-opencode@4.18.0", None),
            (
                "oh-my-opencode.json",
                "oh-my-opencode@4.18.0",
                "oh-my-openagent.json",
            ),
            (
                "oh-my-openagent.json",
                "oh-my-openagent@4.19.1",
                "oh-my-opencode.json",
            ),
        ],
    )
    @pytest.mark.parametrize("frozen", [False, True])
    def test_prompt_append_preserves_sisyphus_model(
        self,
        omo_filename,
        plugin,
        stale_filename,
        frozen,
    ):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text(
                "#!/bin/bash\n"
                'if [[ -n "${DOBBYPHUS_RUNTIME_DIR:-}" && "$EUID" != 0 ]]; then\n'
                '  [[ ! -w "$HOME/.config/opencode" && ! -w "$EXPECTED_OMO_FILE" ]] || exit 42\n'
                "fi\n"
                "printf 'fake opencode %s\\n' \"$*\"\n"
            )
            fake_opencode.chmod(0o755)

            home = tmppath / "home"
            omo_dir = home / ".config" / "opencode"
            omo_dir.mkdir(parents=True)
            (omo_dir / "opencode.json").write_text(json.dumps({"plugin": [plugin]}))
            omo_file = omo_dir / omo_filename
            omo_file.write_text(
                json.dumps(
                    {
                        "agents": {
                            "sisyphus": {
                                "model": "github-copilot/claude-opus-4.6",
                                "variant": "max",
                            }
                        }
                    }
                )
            )
            stale_file = omo_dir / stale_filename if stale_filename else None
            if stale_file:
                stale_file.write_text(
                    '{"agents": {"sisyphus": {"model": "stale/model"}}}'
                )

            runtime = omo_dir / "runtime-test"
            if frozen:
                (runtime / "node_modules").mkdir(parents=True)
                (home / ".opencode").mkdir()
                fake_bun = fake_bin / "bun"
                fake_bun.write_text("#!/bin/bash\nexit 0\n")
                fake_bun.chmod(0o755)
                subprocess.run(
                    ["bash", str(ACTION_PATH / "scripts/configure.sh")],
                    check=True,
                    capture_output=True,
                    env={
                        **os.environ,
                        "HOME": str(home),
                        "AUTH_JSON": "{}",
                        "ACTION_PATH": str(ACTION_PATH),
                        "OH_MY_OPENCODE_VERSION": plugin.rsplit("@", 1)[1],
                        "DOBBYPHUS_RUNTIME_DIR": str(runtime),
                        "PATH": f"{fake_bin}:{os.environ['PATH']}",
                    },
                )
            result = subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=True,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_PATH),
                    "HOME": str(home),
                    "DOBBYPHUS_RUNTIME_DIR": str(runtime) if frozen else "",
                    "EXPECTED_OMO_FILE": str(omo_file),
                    "OH_MY_OPENCODE_VERSION": plugin.rsplit("@", 1)[1],
                    "PROMPT": "Reply with the single word OK.",
                    "PROMPT_VARS": "{}",
                    "FORMAT_OUTPUT": "false",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            if frozen and os.geteuid() != 0:
                assert not os.access(omo_dir, os.W_OK)
                assert not os.access(omo_file, os.W_OK)
            data = json.loads(omo_file.read_text())
            assert (
                data["agents"]["sisyphus"]["model"] == "github-copilot/claude-opus-4.6"
            )
            assert data["agents"]["sisyphus"]["variant"] == "max"
            assert "prompt_append" in data["agents"]["sisyphus"]
            assert "Sisyphus" not in data["agents"]
            if stale_file:
                assert "prompt_append" not in stale_file.read_text()
            assert (
                "Runtime config: agent=sisyphus provider=github-copilot "
                "model=claude-opus-4.6 variant=max" in result.stdout
            )

    def test_provider_error_output_fails_run(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text(
                "#!/bin/bash\n"
                "printf 'APIError: Your credit balance is too low to access the Anthropic API.\\n' >&2\n"
            )
            fake_opencode.chmod(0o755)

            result = subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=False,
                capture_output=True,
                text=True,
                cwd=tmppath,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_PATH),
                    "HOME": str(tmppath / "home"),
                    "PROMPT": "Reply with the single word OK.",
                    "PROMPT_VARS": "{}",
                    "FORMAT_OUTPUT": "false",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert result.returncode == 1
            state = json.loads((tmppath / ".dobbyphus-state.json").read_text())
            assert (
                state["error_summary"] == "LLM provider quota or credit check failed."
            )
            assert state["failed"] is True

    @pytest.mark.parametrize(
        "script",
        [
            "printf 'APIError: Your credit balance is too low.\\n' >&2\n",
            "echo "
            + shlex.quote(
                json.dumps(
                    {
                        "type": "error",
                        "error": {
                            "name": "APIError",
                            "data": {"message": "Your credit balance is too low."},
                        },
                    }
                )
            )
            + "\n",
        ],
        ids=["stderr", "json_event"],
    )
    def test_formatted_provider_error_fails_run(self, script):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text("#!/bin/bash\n" + script)
            fake_opencode.chmod(0o755)

            result = subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=False,
                capture_output=True,
                text=True,
                cwd=tmppath,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_PATH),
                    "HOME": str(tmppath / "home"),
                    "TMPDIR": str(tmppath),
                    "PROMPT": "Reply with the single word OK.",
                    "PROMPT_VARS": "{}",
                    "FORMAT_OUTPUT": "true",
                    "GITHUB_ACTIONS": "true",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert result.returncode == 1
            state = json.loads((tmppath / ".dobbyphus-state.json").read_text())
            assert (
                state["error_summary"] == "LLM provider quota or credit check failed."
            )

    @pytest.mark.parametrize("format_output", ["true", "false"])
    def test_provider_error_detected_after_slow_log_writer(self, format_output):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text(
                "#!/bin/bash\n"
                "printf 'APIError: Your credit balance is too low.\\n' >&2\n"
            )
            fake_opencode.chmod(0o755)

            real_tee = shutil.which("tee")
            fake_tee = fake_bin / "tee"
            fake_tee.write_text(f'#!/bin/bash\nsleep 1\nexec {real_tee} "$@"\n')
            fake_tee.chmod(0o755)

            result = subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=False,
                capture_output=True,
                text=True,
                cwd=tmppath,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_PATH),
                    "HOME": str(tmppath / "home"),
                    "TMPDIR": str(tmppath),
                    "PROMPT": "Reply with the single word OK.",
                    "PROMPT_VARS": "{}",
                    "FORMAT_OUTPUT": format_output,
                    "GITHUB_ACTIONS": "true",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert result.returncode == 1
            assert "credit balance is too low" in result.stderr
            state = json.loads((tmppath / ".dobbyphus-state.json").read_text())
            assert (
                state["error_summary"] == "LLM provider quota or credit check failed."
            )

    @pytest.mark.parametrize("format_output", ["true", "false"])
    def test_exit_code_and_streams_preserved(self, format_output):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text(
                "#!/bin/bash\necho run-stdout\necho run-stderr >&2\nexit 7\n"
            )
            fake_opencode.chmod(0o755)

            result = subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=False,
                capture_output=True,
                text=True,
                cwd=tmppath,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_PATH),
                    "HOME": str(tmppath / "home"),
                    "TMPDIR": str(tmppath),
                    "PROMPT": "Reply with the single word OK.",
                    "PROMPT_VARS": "{}",
                    "FORMAT_OUTPUT": format_output,
                    "GITHUB_ACTIONS": "true",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert result.returncode == 7
            assert "run-stdout" in result.stdout
            assert "run-stdout" not in result.stderr
            assert "run-stderr" in result.stderr
            assert "run-stderr" not in result.stdout

    @pytest.mark.parametrize(
        "sisyphus",
        [
            {"model": "anthropic/claude-opus-4-7", "reasoning": "max"},
            {
                "models": [
                    {"model": "anthropic/claude-opus-4-7", "reasoning": "max"},
                    "openai/gpt-5.5",
                ]
            },
        ],
        ids=["model", "models"],
    )
    def test_omo5_prompt_append_updates_user_config(self, sisyphus):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text("#!/bin/bash\necho fake opencode\n")
            fake_opencode.chmod(0o755)

            home = tmppath / "home"
            omo_file = home / ".omo" / "omo.jsonc"
            omo_file.parent.mkdir(parents=True)
            omo_file.write_text(
                "// OMO configuration\n"
                + json.dumps({"[opencode]": {"agents": {"sisyphus": sisyphus}}})
            )

            result = subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=False,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_PATH),
                    "HOME": str(home),
                    "OH_MY_OPENCODE_VERSION": "v5.1.2",
                    "PROMPT": "Reply with the single word OK.",
                    "PROMPT_VARS": "{}",
                    "FORMAT_OUTPUT": "false",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert result.returncode == 0, result.stderr
            written = json.loads(omo_file.read_text())["[opencode]"]["agents"][
                "sisyphus"
            ]

        assert "## GitHub Actions Environment" in written.pop("prompt_append")
        assert written == sisyphus
        assert (
            "Runtime config: agent=sisyphus provider=anthropic "
            "model=claude-opus-4-7 variant=max"
        ) in result.stdout

    def test_prompt_append_carries_background_collection_override(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text(
                "#!/bin/bash\nprintf 'fake opencode %s\\n' \"$*\"\n"
            )
            fake_opencode.chmod(0o755)

            home = tmppath / "home"
            omo_dir = home / ".config" / "opencode"
            omo_dir.mkdir(parents=True)
            omo_file = omo_dir / "oh-my-openagent.json"
            omo_file.write_text("{}")

            subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=True,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_PATH),
                    "HOME": str(home),
                    "PROMPT": "Reply with the single word OK.",
                    "PROMPT_VARS": "{}",
                    "FORMAT_OUTPUT": "false",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            append = json.loads(omo_file.read_text())["agents"]["sisyphus"][
                "prompt_append"
            ]

        assert "background_output(task_id=..., block=true)" in append
        assert "run_in_background=false" in append
        assert "600000" not in append
        assert "background_cancel" in append
        assert "any tool, agent, or skill" in append

    def test_preset_background_subagents_flag_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text(
                "#!/bin/bash\n"
                "printf 'fake opencode %s\\n' \"$*\"\n"
                "printf 'BG_SUBAGENTS=%s\\n' \"${OPENCODE_EXPERIMENTAL_BACKGROUND_SUBAGENTS:-unset}\"\n"
            )
            fake_opencode.chmod(0o755)

            result = subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=True,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_PATH),
                    "HOME": str(tmppath / "home"),
                    "PROMPT": "Reply with the single word OK.",
                    "PROMPT_VARS": "{}",
                    "FORMAT_OUTPUT": "false",
                    "MODE": "review",
                    "REVIEW_KEYWORDS": "",
                    "OPENCODE_EXPERIMENTAL_BACKGROUND_SUBAGENTS": "true",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert "BG_SUBAGENTS=true" in result.stdout

    def test_review_mode_leaves_background_subagents_unset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            fake_opencode = fake_bin / "opencode"
            fake_opencode.write_text(
                "#!/bin/bash\n"
                "printf 'fake opencode %s\\n' \"$*\"\n"
                "printf 'BG_SUBAGENTS=%s\\n' \"${OPENCODE_EXPERIMENTAL_BACKGROUND_SUBAGENTS:-unset}\"\n"
            )
            fake_opencode.chmod(0o755)

            env = {
                **os.environ,
                "ACTION_PATH": str(ACTION_PATH),
                "HOME": str(tmppath / "home"),
                "PROMPT": "Reply with the single word OK.",
                "PROMPT_VARS": "{}",
                "FORMAT_OUTPUT": "false",
                "MODE": "review",
                "REVIEW_KEYWORDS": "",
                "PATH": f"{fake_bin}:{os.environ['PATH']}",
            }
            env.pop("OPENCODE_EXPERIMENTAL_BACKGROUND_SUBAGENTS", None)

            result = subprocess.run(
                ["bash", str(RUN_SCRIPT)],
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )

            assert "BG_SUBAGENTS=unset" in result.stdout
