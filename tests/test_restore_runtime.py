import json
import os
import stat
import subprocess
from pathlib import Path

import pytest

RESTORE_SCRIPT = Path(__file__).parent.parent / "scripts" / "restore-runtime.sh"


class TestRestoreRuntime:
    @pytest.mark.parametrize("other_node_modules", ["owned", "foreign", "directory"])
    def test_restore_and_cleanup(self, tmp_path: Path, other_node_modules: str) -> None:
        config_dir = tmp_path / ".config/opencode"
        runtime = config_dir / "runtime.abC123"
        modules = runtime / "node_modules"
        modules.mkdir(parents=True)
        opencode_dir = tmp_path / ".opencode"
        opencode_dir.mkdir()
        owned_link = config_dir / "node_modules"
        owned_link.symlink_to(modules)
        other_path = opencode_dir / "node_modules"
        foreign = tmp_path / "foreign"
        if other_node_modules == "directory":
            other_path.mkdir()
        else:
            other_path.symlink_to(modules if other_node_modules == "owned" else foreign)

        config = config_dir / "opencode.json"
        localized = json.dumps({"plugin": [(modules / "omo").as_uri()], "key": 1})
        config.write_text(localized)
        specs = ["oh-my-openagent@5.1.90"]
        (config_dir / "dobbyphus-plugins.json").write_text(
            json.dumps({"plugin": specs})
        )
        jsonc = opencode_dir / "tui.jsonc"
        jsonc.touch()
        frozen = [config, jsonc, config_dir, opencode_dir]
        for path in frozen:
            path.chmod(path.stat().st_mode & ~0o222)

        env = {
            **os.environ,
            "HOME": str(tmp_path),
            "DOBBYPHUS_RUNTIME_DIR": str(runtime),
        }
        subprocess.run([RESTORE_SCRIPT], env=env, check=True)
        assert all(path.stat().st_mode & stat.S_IWUSR for path in frozen)
        assert json.loads(config.read_text()) == {"plugin": specs, "key": 1}
        assert owned_link.is_symlink()
        assert runtime.is_dir()

        config.write_text(localized)
        config.chmod(0o444)
        for _ in range(2):
            subprocess.run([RESTORE_SCRIPT, "--cleanup"], env=env, check=True)
        assert config.stat().st_mode & stat.S_IWUSR
        assert json.loads(config.read_text()) == {"plugin": specs, "key": 1}
        assert not runtime.exists()
        assert not owned_link.is_symlink()
        assert not (config_dir / "dobbyphus-plugins.json").exists()
        if other_node_modules == "owned":
            assert not other_path.is_symlink()
        elif other_node_modules == "foreign":
            assert other_path.readlink() == foreign
        else:
            assert other_path.is_dir()

    @pytest.mark.parametrize(
        "invalid", [None, "opencode.json", "dobbyphus-plugins.json"]
    )
    def test_cleanup_with_missing_opencode_dir(
        self, tmp_path: Path, invalid: str | None
    ) -> None:
        config_dir = tmp_path / ".config/opencode"
        runtime = config_dir / "runtime.abC123"
        runtime.mkdir(parents=True)
        link = config_dir / "node_modules"
        link.symlink_to(runtime / "node_modules")
        localized = {"plugin": [(runtime / "node_modules/omo").as_uri()]}
        snapshot = {"plugin": ["oh-my-openagent@5.1.90"]}
        for file, value in [
            ("opencode.json", localized),
            ("dobbyphus-plugins.json", snapshot),
        ]:
            path = config_dir / file
            path.write_text("invalid JSON" if file == invalid else json.dumps(value))
            path.chmod(0o444)
        config_dir.chmod(0o555)

        result = subprocess.run(
            [RESTORE_SCRIPT, "--cleanup"],
            env={
                **os.environ,
                "HOME": str(tmp_path),
                "DOBBYPHUS_RUNTIME_DIR": str(runtime),
            },
            capture_output=True,
            text=True,
            check=False,
        )
        config = config_dir / "opencode.json"
        if invalid:
            assert result.returncode == 1
            assert "::warning::Could not restore OpenCode plugin specs" in result.stderr
            assert runtime.is_dir()
            assert link.is_symlink()
            assert (config_dir / "dobbyphus-plugins.json").is_file()
            assert config.read_text() == (
                "invalid JSON" if invalid == config.name else json.dumps(localized)
            )
        else:
            assert result.returncode == 0, result.stderr
            assert not runtime.exists()
            assert json.loads(config.read_text()) == snapshot

    @pytest.mark.parametrize("runtime_path", [None, "outside/runtime.abC123"])
    def test_cleanup_requires_an_action_runtime(
        self, tmp_path: Path, runtime_path: str | None
    ) -> None:
        unrelated = tmp_path / "outside/runtime.abC123"
        unrelated.mkdir(parents=True)
        config_dir = tmp_path / ".config/opencode"
        config_dir.mkdir(parents=True)
        (tmp_path / ".opencode").mkdir()
        config_dir.chmod(0o555)
        env = {**os.environ, "HOME": str(tmp_path)}
        env.pop("DOBBYPHUS_RUNTIME_DIR", None)
        if runtime_path:
            env["DOBBYPHUS_RUNTIME_DIR"] = str(tmp_path / runtime_path)
        result = subprocess.run([RESTORE_SCRIPT, "--cleanup"], env=env, check=False)
        try:
            assert result.returncode == (0 if runtime_path is None else 1)
            assert unrelated.is_dir()
            assert not config_dir.stat().st_mode & stat.S_IWUSR
        finally:
            config_dir.chmod(0o755)
