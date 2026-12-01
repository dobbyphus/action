import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import omo_config

CONFIG_SCRIPT = Path(__file__).parent.parent / "scripts" / "config.py"


def load_config_module():
    config_path = Path(__file__).parent.parent / "scripts" / "config.py"
    spec = importlib.util.spec_from_file_location("config", config_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load config module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


config = load_config_module()
build_auth = config.build_auth
generate_auth = config.generate_auth
generate_omo_config = config.generate_omo_config
parse_provider_list = config.parse_provider_list
derive_provider_lists = config.derive_provider_lists
provider_enabled = config.provider_enabled
build_provider_overrides = config.build_provider_overrides
pin_omo_plugin = config.pin_omo_plugin


def assert_value_error(expected: str, func, *args):
    try:
        func(*args)
    except ValueError as exc:
        assert expected in str(exc)
        return
    raise AssertionError("Expected ValueError")


class TestGenerateAuth:
    def test_empty_when_no_keys(self):
        assert generate_auth(None, None, None) == {}

    def test_anthropic_only(self):
        result = generate_auth("sk-ant-123", None, None)
        assert result == {"anthropic": {"type": "api", "key": "sk-ant-123"}}

    def test_openai_only(self):
        result = generate_auth(None, "sk-openai-123", None)
        assert result == {"openai": {"type": "api", "key": "sk-openai-123"}}

    def test_gemini_only(self):
        result = generate_auth(None, None, "gemini-key")
        assert result == {"google": {"type": "api", "key": "gemini-key"}}

    def test_all_providers(self):
        result = generate_auth("ant", "oai", "gem")
        assert result == {
            "anthropic": {"type": "api", "key": "ant"},
            "openai": {"type": "api", "key": "oai"},
            "google": {"type": "api", "key": "gem"},
        }


class TestBuildAuth:
    def test_base_keys_only(self):
        result = build_auth("ant", None, None, None)
        assert result == {"anthropic": {"type": "api", "key": "ant"}}

    def test_auth_json_merges_and_overrides(self):
        auth_json = '{"openai": {"type": "api", "key": "override"}}'
        result = build_auth("ant", "oai", None, auth_json)
        assert result == {
            "anthropic": {"type": "api", "key": "ant"},
            "openai": {"type": "api", "key": "override"},
        }

    def test_auth_json_empty_object(self):
        result = build_auth("ant", None, None, "{}")
        assert result == {"anthropic": {"type": "api", "key": "ant"}}

    def test_auth_json_empty_string(self):
        result = build_auth("ant", None, None, "")
        assert result == {"anthropic": {"type": "api", "key": "ant"}}


class TestParseProviderList:
    def test_valid_list(self):
        result = parse_provider_list('["anthropic", "openai"]', "ENABLED_PROVIDERS")
        assert result == ["anthropic", "openai"]

    def test_invalid_json(self):
        assert_value_error(
            "ENABLED_PROVIDERS is invalid JSON",
            parse_provider_list,
            "not-json",
            "ENABLED_PROVIDERS",
        )

    def test_invalid_type(self):
        assert_value_error(
            "ENABLED_PROVIDERS must be a JSON array of strings",
            parse_provider_list,
            '{"anthropic": true}',
            "ENABLED_PROVIDERS",
        )

    def test_invalid_items(self):
        assert_value_error(
            "ENABLED_PROVIDERS must be a JSON array of strings",
            parse_provider_list,
            "[1]",
            "ENABLED_PROVIDERS",
        )


class TestProviderSelectionDerivation:
    def test_provider_enabled_treats_no_as_disabled(self):
        assert provider_enabled("yes") is True
        assert provider_enabled("max20") is True
        assert provider_enabled("no") is False
        assert provider_enabled(None) is False

    def test_derive_provider_lists_for_copilot_only(self):
        enabled, disabled = derive_provider_lists(
            {
                "provider_anthropic": "no",
                "provider_openai": "no",
                "provider_google": "no",
                "provider_copilot": "yes",
                "provider_opencode_zen": "no",
                "provider_zai_coding_plan": "no",
                "provider_kimi_for_coding": "no",
                "provider_opencode_go": "no",
            }
        )

        assert enabled == ["github-copilot"]
        assert disabled == [
            "anthropic",
            "openai",
            "google",
            "opencode",
            "zai-coding-plan",
            "kimi-for-coding",
            "opencode-go",
        ]

    def test_derive_provider_lists_maps_opencode_variants(self):
        enabled, disabled = derive_provider_lists(
            {
                "provider_anthropic": "no",
                "provider_openai": "no",
                "provider_google": "no",
                "provider_copilot": "no",
                "provider_opencode_zen": "yes",
                "provider_zai_coding_plan": "yes",
                "provider_kimi_for_coding": "yes",
                "provider_opencode_go": "yes",
            }
        )

        assert enabled == [
            "opencode",
            "zai-coding-plan",
            "kimi-for-coding",
            "opencode-go",
        ]
        assert disabled == ["anthropic", "openai", "google", "github-copilot"]

    def test_build_provider_overrides_derives_both_lists(self):
        result = build_provider_overrides(
            None,
            None,
            {
                "provider_anthropic": "no",
                "provider_openai": "no",
                "provider_google": "no",
                "provider_copilot": "yes",
                "provider_opencode_zen": "no",
                "provider_zai_coding_plan": "no",
                "provider_kimi_for_coding": "no",
                "provider_opencode_go": "no",
            },
        )

        assert result == {
            "enabled_providers": ["github-copilot"],
            "disabled_providers": [
                "anthropic",
                "openai",
                "google",
                "opencode",
                "zai-coding-plan",
                "kimi-for-coding",
                "opencode-go",
            ],
        }

    def test_build_provider_overrides_keeps_explicit_enabled_only(self):
        result = build_provider_overrides(
            '["github-copilot"]',
            None,
            {
                "provider_anthropic": "max20",
                "provider_openai": "no",
                "provider_google": "no",
                "provider_copilot": "yes",
                "provider_opencode_zen": "no",
                "provider_zai_coding_plan": "no",
                "provider_kimi_for_coding": "no",
                "provider_opencode_go": "no",
            },
        )

        assert result == {"enabled_providers": ["github-copilot"]}

    def test_build_provider_overrides_keeps_explicit_disabled_only(self):
        result = build_provider_overrides(
            None,
            '["anthropic"]',
            {
                "provider_anthropic": "no",
                "provider_openai": "no",
                "provider_google": "no",
                "provider_copilot": "yes",
                "provider_opencode_zen": "no",
                "provider_zai_coding_plan": "no",
                "provider_kimi_for_coding": "no",
                "provider_opencode_go": "no",
            },
        )

        assert result == {"disabled_providers": ["anthropic"]}


class TestGenerateOmoConfig:
    def test_git_master_config(self):
        result = generate_omo_config("true", "true")
        assert result["git_master"] == {
            "commit_footer": True,
            "include_co_authored_by": True,
        }

    def test_git_master_config_false(self):
        result = generate_omo_config("false", "false")
        assert result["git_master"] == {
            "commit_footer": False,
            "include_co_authored_by": False,
        }

    def test_git_master_config_mixed(self):
        result = generate_omo_config("true", "false")
        assert result["git_master"] == {
            "commit_footer": True,
            "include_co_authored_by": False,
        }

    def test_git_master_config_partial(self):
        result = generate_omo_config(None, "true")
        assert result["git_master"] == {
            "include_co_authored_by": True,
        }

    def test_git_master_config_none(self):
        result = generate_omo_config()
        assert "git_master" not in result

    def test_builtin_skills_default_disabled(self):
        result = generate_omo_config()
        assert result["disabled_skills"] == [
            "git-master",
            "playwright",
            "frontend-ui-ux",
        ]

    def test_builtin_skills_all_enabled(self):
        result = generate_omo_config(
            None,
            None,
            "true",
            "true",
            "true",
        )
        assert "disabled_skills" not in result

    def test_builtin_skills_partial_enabled(self):
        result = generate_omo_config(
            None,
            None,
            "true",
            None,
            "true",
        )
        assert result["disabled_skills"] == ["playwright"]


class TestPinOmoPlugin:
    def test_pins_installer_plugin_to_resolved_version(self):
        result = pin_omo_plugin(
            {"plugin": ["other-plugin", "oh-my-opencode@latest"]},
            "v4.19.0",
        )

        assert result["plugin"] == [
            "other-plugin",
            "oh-my-opencode@4.19.0",
        ]

    def test_leaves_config_without_omo_plugin_unchanged(self):
        original = {"plugin": ["other-plugin"]}

        assert pin_omo_plugin(original, "v4.19.0") == original


class TestMainDelegationTools:
    def run_config(self, home: str, **overrides: str) -> dict:
        env = {
            "PATH": os.environ["PATH"],
            "PYTHONDONTWRITEBYTECODE": "1",
            "HOME": home,
            "ANTHROPIC_API_KEY": "test-key",
            **overrides,
        }
        subprocess.run(
            [sys.executable, str(CONFIG_SCRIPT)],
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        omo_file = Path(home) / ".config" / "opencode" / "oh-my-openagent.json"
        return json.loads(omo_file.read_text())

    def test_review_mode_keeps_delegation_tools_enabled(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            generated = self.run_config(tmpdir, MODE="review")

        assert "disabled_tools" not in generated

    def test_review_mode_preserves_user_disabled_tools(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            generated = self.run_config(
                tmpdir,
                MODE="review",
                OMO_CONFIG_JSON='{"disabled_tools": ["look_at"]}',
            )

        assert generated["disabled_tools"] == ["look_at"]


OMO5_INSTALLER_CONFIG = """// OMO configuration
{
  "$schema": "https://example.com/omo.schema.json",
  "[opencode]": {  // written by the installer
    "agents": {"sisyphus": {"model": "anthropic/claude-opus-4-7", "variant": "max"},},
  },
}
"""


class TestOmoMajorVersion:
    def test_parses_resolved_and_bare_versions(self):
        assert [
            omo_config.omo_major_version(v) for v in ("v5.1.2", "5", "v4.19.0")
        ] == [5, 5, 4]
        assert omo_config.omo_major_version("latest") is None


class TestMainOmo5Config:
    def run_config(self, home: Path, **overrides: str):
        env = {
            "PATH": os.environ["PATH"],
            "PYTHONDONTWRITEBYTECODE": "1",
            "HOME": str(home),
            "ANTHROPIC_API_KEY": "test-key",
            "OH_MY_OPENCODE_VERSION": "v5.1.2",
            **overrides,
        }
        return subprocess.run(
            [sys.executable, str(CONFIG_SCRIPT)],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )

    def test_writes_opencode_block_of_user_config(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            omo_file = home / ".omo" / "omo.jsonc"
            omo_file.parent.mkdir()
            omo_file.write_text(OMO5_INSTALLER_CONFIG)

            result = self.run_config(
                home,
                COMMIT_FOOTER="false",
                OMO_CONFIG_JSON='{"agents": {"sisyphus": {"variant": "high"}}}',
            )

            assert result.returncode == 0, result.stderr
            document = json.loads(omo_file.read_text())
            legacy_file = home / ".config" / "opencode" / "oh-my-openagent.json"
            assert not legacy_file.exists()

        assert document["$schema"] == "https://example.com/omo.schema.json"
        block = document["[opencode]"]
        assert block["agents"]["sisyphus"] == {
            "model": "anthropic/claude-opus-4-7",
            "variant": "high",
        }
        assert block["disabled_skills"] == [
            "git-master",
            "playwright",
            "frontend-ui-ux",
            "frontend",
        ]
        assert block["git_master"] == {"commit_footer": False}

    def test_models_override_replaces_installer_model(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            omo_file = home / ".omo" / "omo.jsonc"
            omo_file.parent.mkdir()
            omo_file.write_text(OMO5_INSTALLER_CONFIG)

            result = self.run_config(
                home,
                OMO_CONFIG_JSON='{"agents": {"sisyphus": {"models": ["a/b"]}}}',
            )

            assert result.returncode == 0, result.stderr
            document = json.loads(omo_file.read_text())

        assert document["[opencode]"]["agents"]["sisyphus"] == {"models": ["a/b"]}

    def test_writes_existing_omo_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            home = Path(tmpdir)
            omo_file = home / ".omo" / "omo.json"
            omo_file.parent.mkdir()
            omo_file.write_text('{"[opencode]": {}}')

            result = self.run_config(home)

            assert result.returncode == 0, result.stderr
            assert (
                "git-master"
                in json.loads(omo_file.read_text())["[opencode]"]["disabled_skills"]
            )
            assert not (home / ".omo" / "omo.jsonc").exists()

    def test_missing_user_config_fails(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = self.run_config(Path(tmpdir))

        assert result.returncode == 1
        assert "omo.jsonc" in result.stderr


class TestPreinstallPlugins:
    def test_plugins_use_preinstalled_packages(self, tmp_path, monkeypatch):
        calls = []
        monkeypatch.setattr(
            config.subprocess, "run", lambda command, **kwargs: calls.append(command)
        )
        original = {
            "plugin": [
                "oh-my-openagent@5.1.90",
                ["@scope/plugin@>=1 <2 || ^3", {"option": True}],
                "@scope/unpinned",
                "untagged",
                "file:///local/plugin.js",
            ]
        }
        result = config.preinstall_plugins(original, tmp_path)
        assert result["plugin"] == [
            (tmp_path / "node_modules/oh-my-openagent").as_uri(),
            [(tmp_path / "node_modules/@scope/plugin").as_uri(), {"option": True}],
            (tmp_path / "node_modules/@scope/unpinned").as_uri(),
            (tmp_path / "node_modules/untagged").as_uri(),
            "file:///local/plugin.js",
        ]
        command = calls[0]
        assert "--ignore-scripts" in command
        assert command[command.index("--cache-dir") + 1] == str(tmp_path / "cache")
        assert command[command.index("--") + 1 :] == [
            "oh-my-openagent@5.1.90",
            "@scope/plugin@>=1 <2 || ^3",
            "@scope/unpinned",
            "untagged",
        ]
        assert original["plugin"][0] == "oh-my-openagent@5.1.90"

    def test_non_registry_plugins_keep_their_specs(self, tmp_path, monkeypatch):
        def unexpected_install(*args, **kwargs):
            raise AssertionError("Non-registry plugins should use OpenCode's loader")

        monkeypatch.setattr(config.subprocess, "run", unexpected_install)
        original = {
            "plugin": [
                "github:jonschlinkert/is-number",
                "owner/plugin#main",
                "git@github.com:owner/plugin.git",
                "https://registry.npmjs.org/is-number/-/is-number-7.0.0.tgz",
                "plugin@https://example.com/plugin.tgz",
                "plugin.tgz",
                "plugin@local.tgz",
                "npm:is-number@7.0.0",
                "oh-my-openagent@npm:@scope/plugin@latest",
                "file:///local/plugin.js",
                "./plugin.js",
                "../plugin.js",
                "/local/plugin.js",
                ["plugin@file:./plugin", {"option": True}],
            ]
        }
        assert config.preinstall_plugins(original, tmp_path) == original
        assert pin_omo_plugin(original, "v2.0.0") == original

    def test_plugin_specs_round_trip_across_versions(self, tmp_path, monkeypatch):
        monkeypatch.setenv("HOME", str(tmp_path))
        directory = tmp_path / ".config/opencode"
        directory.mkdir(parents=True)
        target = directory / "opencode.json"
        original = {"plugin": ["oh-my-openagent@1.0.0"], "model": "keep/model"}
        updated = pin_omo_plugin(original, "v2.0.0")
        (directory / "dobbyphus-plugins.json").write_text(
            json.dumps({"plugin": updated["plugin"]})
        )
        target.write_text(
            json.dumps({**updated, "plugin": ["file:///new-runtime/plugin"]})
        )
        config.restore_plugin_specs()
        assert json.loads(target.read_text()) == {
            "plugin": ["oh-my-openagent@2.0.0"],
            "model": "keep/model",
        }
