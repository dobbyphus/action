import json
import os
import subprocess
import tempfile
import textwrap
from pathlib import Path

import pytest

ACTION_YAML = Path(__file__).parent.parent / "action.yaml"
INSTALL_SCRIPT = Path(__file__).parent.parent / "scripts" / "install.sh"
CONFIGURE_SCRIPT = Path(__file__).parent.parent / "scripts" / "configure.sh"
RESTORE_SCRIPT = Path(__file__).parent.parent / "scripts" / "restore-runtime.sh"
VERSION_SCRIPT = Path(__file__).parent.parent / "scripts" / "version.sh"


class TestProviderInstallInputs:
    def test_action_exposes_extended_provider_inputs(self):
        action_text = ACTION_YAML.read_text()

        assert "provider_opencode_zen:" in action_text
        assert "provider_zai_coding_plan:" in action_text
        assert "provider_kimi_for_coding:" in action_text
        assert "provider_opencode_go:" in action_text

        assert (
            "PROVIDER_OPENCODE_ZEN: ${{ inputs.provider_opencode_zen }}" in action_text
        )
        assert (
            "PROVIDER_ZAI_CODING_PLAN: ${{ inputs.provider_zai_coding_plan }}"
            in action_text
        )
        assert (
            "PROVIDER_KIMI_FOR_CODING: ${{ inputs.provider_kimi_for_coding }}"
            in action_text
        )
        assert "PROVIDER_OPENCODE_GO: ${{ inputs.provider_opencode_go }}" in action_text

    def test_configure_receives_provider_inputs(self):
        action_text = ACTION_YAML.read_text()

        assert "PROVIDER_ANTHROPIC: ${{ inputs.provider_anthropic }}" in action_text
        assert "PROVIDER_OPENAI: ${{ inputs.provider_openai }}" in action_text
        assert "PROVIDER_GOOGLE: ${{ inputs.provider_google }}" in action_text
        assert "PROVIDER_COPILOT: ${{ inputs.provider_copilot }}" in action_text
        assert (
            "PROVIDER_OPENCODE_ZEN: ${{ inputs.provider_opencode_zen }}" in action_text
        )
        assert (
            "PROVIDER_ZAI_CODING_PLAN: ${{ inputs.provider_zai_coding_plan }}"
            in action_text
        )
        assert (
            "PROVIDER_KIMI_FOR_CODING: ${{ inputs.provider_kimi_for_coding }}"
            in action_text
        )
        assert "PROVIDER_OPENCODE_GO: ${{ inputs.provider_opencode_go }}" in action_text

    def test_action_exposes_opencode_print_logs_input(self):
        action_text = ACTION_YAML.read_text()

        assert "opencode_print_logs:" in action_text
        assert "Include raw opencode runtime logs" in action_text
        assert "OPENCODE_PRINT_LOGS: ${{ inputs.opencode_print_logs }}" in action_text

    def test_action_passes_create_only_replay_input(self):
        action_text = ACTION_YAML.read_text()

        assert "replay_new_branch_only:" in action_text
        assert (
            "REPLAY_NEW_BRANCH_ONLY: ${{ inputs.replay_new_branch_only }}"
            in action_text
        )

    def test_teardown_outcomes_reach_final_status(self, tmp_path: Path) -> None:
        action = ACTION_YAML.read_text()
        assert (
            action.index("- name: Replay commits as signed")
            < action.index("- name: Restore OpenCode config and clean up runtime")
            < action.index("- name: Determine final exit code")
        )
        cleanup = action.split(
            "- name: Restore OpenCode config and clean up runtime", 1
        )[1].split("\n    - name:", 1)[0]
        assert "id: cleanup_runtime" in cleanup
        assert "if: always()" in cleanup
        step = action.split("- name: Determine final exit code", 1)[1]
        script = textwrap.dedent(
            step.split("run: |\n", 1)[1].split("\n    - name:", 1)[0]
        )
        cases = [
            ("0", "", "success", "success", "0"),
            ("0", "", "failure", "success", "1"),
            ("0", "", "success", "failure", "1"),
            ("0", "1", "skipped", "success", "1"),
            ("0", "0", "skipped", "success", "0"),
            ("1", "", "skipped", "failure", "1"),
            ("", "", "skipped", "success", ""),
        ]
        for agent, review, replay, cleanup_outcome, expected in cases:
            rendered = script
            for expression, value in [
                ("steps.review_baseline.outputs.skip", "false"),
                ("steps.agent.outputs.exit_code", agent),
                ("steps.review_output.outputs.exit_code", review),
                ("steps.replay.outcome", replay),
                ("steps.cleanup_runtime.outcome", cleanup_outcome),
            ]:
                rendered = rendered.replace("${{ " + expression + " }}", value)
            output = tmp_path / "output"
            output.write_text("")
            subprocess.run(
                ["bash", "-e", "-c", rendered],
                env={**os.environ, "GITHUB_OUTPUT": str(output)},
                check=True,
            )
            assert output.read_text().strip() == "exit_code=" + expected

    def test_action_exposes_bot_login_input(self):
        action_text = ACTION_YAML.read_text()

        assert "bot_login:" in action_text
        assert "required for pull_request" in action_text

    def test_review_output_verification_uses_pagination(self):
        action_text = ACTION_YAML.read_text()

        assert "Resolve actor login" in action_text
        assert "Add eyes reaction" in action_text
        assert "Capture review baseline" in action_text
        assert "Verify review output" in action_text
        assert "gh api --paginate" in action_text
        assert "steps.mode.outputs.value == 'review'" in action_text
        assert "REQUESTED_REVIEWER_LOGIN" in action_text
        assert "REACTION_USER_LOGIN" in action_text
        assert (
            action_text.count("steps.context.outputs.context_type == 'pr_opened'") == 3
        )

    def test_install_receives_token_and_configure_receives_omo_version(self):
        action_text = ACTION_YAML.read_text()

        install_step = action_text.split("- name: Install", 1)[1].split(
            "- name: Configure", 1
        )[0]
        configure_step = action_text.split("- name: Configure", 1)[1].split(
            "# === RUN AGENT ===", 1
        )[0]

        assert "GH_TOKEN: ${{ inputs.github_token }}" in install_step
        assert "env -u GH_TOKEN" in INSTALL_SCRIPT.read_text()
        assert (
            "OH_MY_OPENCODE_VERSION: ${{ steps.version.outputs.oh_my_opencode }}"
            in configure_step
        )

    def test_configure_does_not_receive_mode(self):
        action_text = ACTION_YAML.read_text()

        configure_step = action_text.split("- name: Configure", 1)[1].split(
            "# === RUN AGENT ===", 1
        )[0]
        run_agent_step = action_text.split("- name: Run agent", 1)[1].split(
            "- name: Verify review output", 1
        )[0]

        # MODE belongs to prompt selection in the Run step, not config generation.
        assert "MODE: ${{ steps.mode.outputs.value }}" not in configure_step
        assert "MODE: ${{ steps.mode.outputs.value }}" in run_agent_step

    def test_latest_omo_version_comes_from_npm(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()
            output = tmppath / "output"

            (fake_bin / "gh").write_text("#!/bin/bash\necho v1.18.4\n")
            (fake_bin / "curl").write_text(
                "#!/bin/bash\n"
                '[[ "$*" == *registry.npmjs.org/oh-my-opencode/latest* ]] '
                "|| exit 2\n"
                "printf '%s\\n' '{\"version\":\"4.19.1\"}'\n"
            )
            for command in ("gh", "curl"):
                (fake_bin / command).chmod(0o755)

            subprocess.run(
                ["bash", str(VERSION_SCRIPT)],
                check=True,
                env={
                    **os.environ,
                    "GITHUB_OUTPUT": str(output),
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert output.read_text().splitlines() == [
                "opencode=v1.18.4",
                "oh_my_opencode=v4.19.1",
            ]

    @pytest.mark.parametrize(
        ("requested", "expected"),
        [("beta", "v5.1.0"), ("^5.1", "^5.1"), ("v5.1.2", "v5.1.2")],
    )
    def test_omo_dist_tags_resolve_and_ranges_pass_through(self, requested, expected):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()
            output = tmppath / "output"

            (fake_bin / "curl").write_text(
                "#!/bin/bash\n"
                '[[ "$*" == *registry.npmjs.org/oh-my-opencode/beta* ]] || exit 2\n'
                "printf '%s\\n' '{\"version\":\"5.1.0\"}'\n"
            )
            (fake_bin / "curl").chmod(0o755)

            subprocess.run(
                ["bash", str(VERSION_SCRIPT)],
                check=True,
                env={
                    **os.environ,
                    "GITHUB_OUTPUT": str(output),
                    "OPENCODE_VERSION": "v1.18.33",
                    "OH_MY_OPENCODE_VERSION": requested,
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert output.read_text().splitlines()[1] == f"oh_my_opencode={expected}"

    def test_review_output_verification_is_folded_into_final_status(self):
        action_text = ACTION_YAML.read_text()

        assert "continue-on-error: true" in action_text
        assert "Determine final exit code" in action_text
        assert "steps.review_output.outputs.exit_code" in action_text
        assert "steps.final_status.outputs.exit_code" in action_text

    def test_install_passes_extended_provider_flags(self):
        install_text = INSTALL_SCRIPT.read_text()

        assert '--opencode-zen="${PROVIDER_OPENCODE_ZEN:-no}"' in install_text
        assert '--zai-coding-plan="${PROVIDER_ZAI_CODING_PLAN:-no}"' in install_text
        assert '--kimi-for-coding="${PROVIDER_KIMI_FOR_CODING:-no}"' in install_text
        assert '--opencode-go="${PROVIDER_OPENCODE_GO:-no}"' in install_text

    def test_install_rejects_bad_release_digest(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            fake_bin = tmppath / "bin"
            fake_bin.mkdir()

            (fake_bin / "uname").write_text(
                '#!/bin/bash\n[[ "$1" == "-s" ]] && echo Darwin || echo arm64\n'
            )
            (fake_bin / "gh").write_text(
                "#!/bin/bash\n"
                "printf '%s\\n' "
                '\'{"assets":[{"name":"opencode-darwin-arm64.zip",'
                '"browser_download_url":"https://example.invalid/opencode.zip",'
                '"digest":"sha256:0000000000000000000000000000000000000000000000000000000000000000"}]}\'\n'
            )
            (fake_bin / "curl").write_text(
                "#!/bin/bash\n"
                "while [[ $# -gt 0 ]]; do\n"
                '  if [[ "$1" == "-o" ]]; then printf bad > "$2"; exit 0; fi\n'
                "  shift\n"
                "done\n"
            )
            for command in ("uname", "gh", "curl"):
                (fake_bin / command).chmod(0o755)

            result = subprocess.run(
                ["bash", str(INSTALL_SCRIPT)],
                check=False,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "HOME": str(tmppath / "home"),
                    "OPENCODE_VERSION": "v1.18.4",
                    "OH_MY_OPENCODE_VERSION": "v4.19.0",
                    "PATH": f"{fake_bin}:{os.environ['PATH']}",
                },
            )

            assert result.returncode != 0
            assert "Checksum verification failed" in result.stderr

    def test_configure_dumps_only_top_level_opencode_config_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmppath = Path(tmpdir)
            home = tmppath / "home"
            config_dir = home / ".config" / "opencode"
            nested = config_dir / "node_modules"
            nested.mkdir(parents=True)
            (nested / "ignored.json").write_text('{"nested": true}')

            result = subprocess.run(
                ["bash", str(CONFIGURE_SCRIPT)],
                check=True,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_YAML.parent),
                    "HOME": str(home),
                    "AUTH_JSON": '{"github-copilot": {"type": "oauth", "refresh": "x", "access": "x", "expires": 0}}',
                    "PROVIDER_ANTHROPIC": "no",
                    "PROVIDER_COPILOT": "yes",
                },
            )

            assert "==> " in result.stdout
            assert "opencode.json" in result.stdout
            assert "oh-my-openagent.json" in result.stdout
            assert "ignored.json" not in result.stdout
            assert '{"nested": true}' not in result.stdout

    def test_configure_dumps_omo5_user_config(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir) / "home"
            omo_file = home / ".omo" / "omo.jsonc"
            omo_file.parent.mkdir(parents=True)
            omo_file.write_text('{"[opencode]": {}}')

            result = subprocess.run(
                ["bash", str(CONFIGURE_SCRIPT)],
                check=True,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_YAML.parent),
                    "HOME": str(home),
                    "AUTH_JSON": "{}",
                    "OH_MY_OPENCODE_VERSION": "v5.1.2",
                },
            )

            assert f"==> {omo_file}" in result.stdout
            assert "disabled_skills" in result.stdout

    def test_configure_selects_legacy_omo_config_for_legacy_plugin(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir) / "home"
            config_dir = home / ".config" / "opencode"
            config_dir.mkdir(parents=True)
            legacy_file = config_dir / "oh-my-opencode.json"
            legacy_file.write_text(
                '{"agents": {"sisyphus": {"model": "legacy/model"}}}'
            )
            canonical_file = config_dir / "oh-my-openagent.json"
            canonical_file.write_text(
                '{"agents": {"sisyphus": {"model": "stale/model"}}}'
            )
            (config_dir / "opencode.json").write_text(
                '{"plugin": ["oh-my-opencode@4.18.0"]}'
            )

            subprocess.run(
                ["bash", str(CONFIGURE_SCRIPT)],
                check=True,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_YAML.parent),
                    "HOME": str(home),
                    "AUTH_JSON": '{"github-copilot": {"type": "oauth"}}',
                    "PROVIDER_ANTHROPIC": "no",
                    "PROVIDER_COPILOT": "yes",
                },
            )

            assert "legacy/model" in legacy_file.read_text()
            assert "disabled_skills" in legacy_file.read_text()
            assert "disabled_skills" not in canonical_file.read_text()

    def test_configure_selects_canonical_omo_config_for_config_override(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir) / "home"
            config_dir = home / ".config" / "opencode"
            config_dir.mkdir(parents=True)
            legacy_file = config_dir / "oh-my-opencode.json"
            legacy_file.write_text('{"agents": {"sisyphus": {"model": "stale/model"}}}')
            (config_dir / "opencode.json").write_text(
                '{"plugin": ["oh-my-opencode@4.18.0"]}'
            )

            subprocess.run(
                ["bash", str(CONFIGURE_SCRIPT)],
                check=True,
                capture_output=True,
                text=True,
                env={
                    **os.environ,
                    "ACTION_PATH": str(ACTION_YAML.parent),
                    "HOME": str(home),
                    "AUTH_JSON": '{"github-copilot": {"type": "oauth"}}',
                    "CONFIG_JSON": '{"plugin": ["oh-my-openagent@4.19.1"]}',
                    "PROVIDER_ANTHROPIC": "no",
                    "PROVIDER_COPILOT": "yes",
                },
            )

            canonical_file = config_dir / "oh-my-openagent.json"
            assert "disabled_skills" in canonical_file.read_text()
            assert "disabled_skills" not in legacy_file.read_text()

    def test_configure_freezes_prepopulated_runtime(self, tmp_path):
        home = tmp_path / "home"
        config_dir = home / ".config" / "opencode"
        runtime = config_dir / "runtime-test"
        (runtime / "node_modules").mkdir(parents=True)
        binary_dir = home / ".opencode"
        binary_dir.mkdir()
        (home / ".omo").mkdir()
        (home / ".omo/omo.jsonc").write_text('{"[opencode]": {}}')
        (config_dir / "opencode.json").write_text(
            '{"plugin":["file:///local/plugin.js"]}'
        )
        try:
            result = subprocess.run(
                ["bash", str(CONFIGURE_SCRIPT)],
                check=False,
                text=True,
                capture_output=True,
                env={
                    **os.environ,
                    "HOME": str(home),
                    "AUTH_JSON": "{}",
                    "ACTION_PATH": str(ACTION_YAML.parent),
                    "OH_MY_OPENCODE_VERSION": "v5.1.90",
                    "DOBBYPHUS_RUNTIME_DIR": str(runtime),
                },
            )
            assert result.returncode == 0, result.stderr
            for directory in [config_dir, binary_dir]:
                assert (
                    directory / "node_modules"
                ).resolve() == runtime / "node_modules"
                if os.geteuid() == 0:
                    assert "::warning::" in result.stderr
                    assert os.access(directory, os.W_OK)
                else:
                    assert directory.stat().st_mode & 0o222 == 0
            if os.geteuid() != 0:
                assert (config_dir / "opencode.json").stat().st_mode & 0o222 == 0
        finally:
            for directory in [config_dir, binary_dir]:
                directory.chmod(0o755)
                for path in directory.glob("*.json"):
                    path.chmod(0o644)


class TestRuntimeInstall:
    @pytest.fixture
    def install_env(self, tmp_path: Path) -> dict[str, str]:
        bin_dir = tmp_path / ".opencode/bin"
        bin_dir.mkdir(parents=True)
        for name, body in {
            "opencode": "echo 1.19.6",
            "tmux": "exit 0",
            "bun": (
                'if [[ "$1" == add ]]; then\n'
                '  [[ -f "$3/package.json" ]] || exit 1\n'
                '  mkdir -p "$3/node_modules"\n'
                "fi"
            ),
        }.items():
            path = bin_dir / name
            path.write_text(f"#!/bin/bash\n{body}\n")
            path.chmod(0o755)
        env = {
            **os.environ,
            "HOME": str(tmp_path),
            "PATH": f"{bin_dir}:{os.environ['PATH']}",
            "ACTION_PATH": str(ACTION_YAML.parent),
            "AUTH_JSON": "{}",
            "OPENCODE_VERSION": "v1.19.6",
            "OH_MY_OPENCODE_VERSION": "v5.1.90",
            "GITHUB_PATH": str(tmp_path / "github-path"),
            "GITHUB_ENV": str(tmp_path / "github-env"),
        }
        env.pop("DOBBYPHUS_RUNTIME_DIR", None)
        env.pop("CONFIG_JSON", None)
        return env

    @pytest.mark.parametrize(
        ("requested", "mode", "formatted"),
        [("latest", "review", "true"), ("2.5.1", "agent", "false")],
    )
    def test_native_run_isolated_from_omo(
        self,
        tmp_path: Path,
        install_env: dict[str, str],
        requested: str,
        mode: str,
        formatted: str,
    ) -> None:
        binary = tmp_path / ".opencode/bin"
        (binary / "gh").write_text("#!/bin/sh\necho v2.5.1\n")
        (binary / "gh").chmod(0o755)
        for name in ("curl", "bun"):
            (binary / name).write_text("#!/bin/sh\nexit 99\n")
            (binary / name).chmod(0o755)
        (binary / "opencode").write_text(
            "#!/bin/bash\n"
            'if [[ "$1" == --version ]]; then echo "opencode v2.5.1"; exit; fi\n'
            '[[ "$1 $2" == "run --standalone" ]] || exit 42\n'
            'cp "$OPENCODE_CONFIG_DIR/opencode.json" config.json\n'
            'cp "$XDG_DATA_HOME/opencode/auth.json" auth.json\n'
            'printf "%s" "${!#}" > prompt.txt\n'
        )
        stale = tmp_path / ".config/opencode/oh-my-openagent.json"
        stale.parent.mkdir(parents=True)
        stale.write_text("{}")
        output = tmp_path / "output"
        auth = {"anthropic": {"type": "api", "key": "test-key"}}
        env = {
            **install_env,
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_OUTPUT": str(output),
            "OPENCODE_VERSION": requested,
            "OH_MY_OPENCODE_VERSION": "latest",
            "AUTH_JSON": json.dumps(auth),
            "CONFIG_JSON": '{"agents":{"build":{"mode":"primary"}}}',
            "PRIMARY_MODEL": "anthropic/test-model",
            "PROVIDER_ANTHROPIC": "yes",
            "MODE": mode,
            "APPROVE": "false",
            "PROMPT_VARS": '{"bot_name":"testbot","pr_number":99}',
            "AGENT_KEYWORDS": "ultrawork",
            "REVIEW_KEYWORDS": "omo-review-keyword",
            "GITHUB_ACTIONS": "true",
            "FORMAT_OUTPUT": formatted,
        }
        subprocess.run([VERSION_SCRIPT], env=env, check=True)
        (version,) = output.read_text().splitlines()
        env["OPENCODE_VERSION"] = version.removeprefix("opencode=")
        output.write_text("")
        subprocess.run([INSTALL_SCRIPT], env=env, check=True)
        native = Path(output.read_text().strip().removeprefix("native_dir="))
        env["DOBBYPHUS_NATIVE_DIR"] = str(native)
        subprocess.run([CONFIGURE_SCRIPT], env=env, check=True)
        subprocess.run(
            [INSTALL_SCRIPT.with_name("run.sh")], cwd=tmp_path, env=env, check=True
        )
        subprocess.run([RESTORE_SCRIPT, "--cleanup"], env=env, check=True)

        assert not native.exists()
        assert stale.read_text() == "{}"
        assert json.loads((tmp_path / "auth.json").read_text()) == auth
        config = json.loads((tmp_path / "config.json").read_text())
        assert config["model"] == "anthropic/test-model"
        assert config["agents"]["build"]["mode"] == "primary"
        assert config["enabled_providers"] == ["anthropic"]
        assert "plugin" not in config
        prompt = (tmp_path / "prompt.txt").read_text()
        assert "GitHub Actions as `testbot`" in prompt
        assert "NEVER approve" in prompt
        assert "native subagent" in prompt
        assert "background_output" not in prompt
        assert "ultrawork" not in prompt
        assert "omo-review-keyword" not in prompt
        if mode == "review":
            assert "Review PR #99" in prompt

    def test_cleanup_removes_snapshot_before_next_install(
        self, tmp_path: Path, install_env: dict[str, str]
    ) -> None:
        config = tmp_path / ".config/opencode/opencode.json"
        config.parent.mkdir(parents=True)
        specs = ["oh-my-openagent@5.1.90"]
        config.write_text(json.dumps({"plugin": specs}))
        omo_config = tmp_path / ".omo/omo.jsonc"
        omo_config.parent.mkdir()
        omo_config.write_text('{"[opencode]": {}}')
        env_file = Path(install_env["GITHUB_ENV"])

        def install_and_configure() -> dict[str, str]:
            env_file.write_text("")
            subprocess.run([INSTALL_SCRIPT], env=install_env, check=True)
            key, runtime = env_file.read_text().strip().split("=", 1)
            runtime_env = {**install_env, key: runtime}
            subprocess.run([CONFIGURE_SCRIPT], env=runtime_env, check=True)
            return runtime_env

        runtime_env = install_and_configure()
        subprocess.run([RESTORE_SCRIPT, "--cleanup"], env=runtime_env, check=True)

        # Configure without the marker follows the older action's path.
        local_plugin = tmp_path / "my-plugin.js"
        local_plugin.touch()
        specs.append(local_plugin.as_uri())
        # Native OpenCode startup can initialize its own package in the parent.
        config.with_name("package.json").write_text("{}")
        subprocess.run(
            [CONFIGURE_SCRIPT],
            env={**install_env, "CONFIG_JSON": json.dumps({"plugin": specs})},
            check=True,
        )
        assert json.loads(config.read_text())["plugin"] == specs

        runtime_env = install_and_configure()
        try:
            assert local_plugin.as_uri() in json.loads(config.read_text())["plugin"]
        finally:
            subprocess.run([RESTORE_SCRIPT, "--cleanup"], env=runtime_env, check=True)

    def test_failed_initial_add_can_be_cleaned_up(
        self, tmp_path: Path, install_env: dict[str, str]
    ) -> None:
        bun = tmp_path / ".opencode/bin/bun"
        bun.write_text('#!/bin/bash\nmkdir -p "$3/node_modules"\nexit 42\n')
        result = subprocess.run([INSTALL_SCRIPT], env=install_env, check=False)
        assert result.returncode == 42
        key, runtime = Path(install_env["GITHUB_ENV"]).read_text().strip().split("=", 1)
        assert (Path(runtime) / "node_modules").is_dir()
        subprocess.run(
            [RESTORE_SCRIPT, "--cleanup"], env={**install_env, key: runtime}, check=True
        )
        assert not Path(runtime).exists()
