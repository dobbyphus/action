#!/usr/bin/env python3

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import omo_config


def read_json_object(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} contains invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise TypeError(f"{path} must contain a JSON object")
    return data


def parse_json_object(value: str, name: str) -> dict:
    try:
        data = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{name} is invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise TypeError(f"{name} must be a JSON object")
    return data


def parse_provider_list(value: str, name: str) -> list[str]:
    try:
        data = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{name} is invalid JSON: {exc}") from exc
    if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
        raise ValueError(f"{name} must be a JSON array of strings")
    return data


def provider_enabled(value: str | None) -> bool:
    return value is not None and value.strip().lower() != "no"


def derive_provider_lists(
    provider_settings: dict[str, str | None],
) -> tuple[list[str], list[str]]:
    provider_map = {
        "provider_anthropic": "anthropic",
        "provider_openai": "openai",
        "provider_google": "google",
        "provider_copilot": "github-copilot",
        "provider_opencode_zen": "opencode",
        "provider_zai_coding_plan": "zai-coding-plan",
        "provider_kimi_for_coding": "kimi-for-coding",
        "provider_opencode_go": "opencode-go",
    }

    enabled = []
    disabled = []

    for input_name, provider_id in provider_map.items():
        value = provider_settings.get(input_name)
        if provider_enabled(value):
            enabled.append(provider_id)
        else:
            disabled.append(provider_id)

    return enabled, disabled


def build_provider_overrides(
    enabled_providers: str | None,
    disabled_providers: str | None,
    provider_settings: dict[str, str | None],
) -> dict:
    provider_overrides = {}

    if enabled_providers:
        provider_overrides["enabled_providers"] = parse_provider_list(
            enabled_providers,
            "ENABLED_PROVIDERS",
        )

    if disabled_providers:
        provider_overrides["disabled_providers"] = parse_provider_list(
            disabled_providers,
            "DISABLED_PROVIDERS",
        )

    if provider_overrides:
        return provider_overrides

    if any(value is not None for value in provider_settings.values()):
        inferred_enabled, inferred_disabled = derive_provider_lists(provider_settings)
        provider_overrides["enabled_providers"] = inferred_enabled
        provider_overrides["disabled_providers"] = inferred_disabled

    return provider_overrides


def generate_auth(
    anthropic_key: str | None,
    openai_key: str | None,
    gemini_key: str | None,
) -> dict:
    auth = {}
    if anthropic_key:
        auth["anthropic"] = {"type": "api", "key": anthropic_key}
    if openai_key:
        auth["openai"] = {"type": "api", "key": openai_key}
    if gemini_key:
        auth["google"] = {"type": "api", "key": gemini_key}
    return auth


def build_auth(
    anthropic_key: str | None,
    openai_key: str | None,
    gemini_key: str | None,
    auth_json: str | None,
) -> dict:
    auth = generate_auth(anthropic_key, openai_key, gemini_key)
    if auth_json is None or not auth_json.strip():
        return auth
    auth_override = parse_json_object(auth_json, "AUTH_JSON")
    return merge_configs(auth, auth_override)


def generate_omo_config(
    commit_footer: str | None = None,
    include_co_authored_by: str | None = None,
    enable_git_master: str | None = None,
    enable_playwright: str | None = None,
    enable_frontend_ui_ux: str | None = None,
) -> dict:
    config: dict[str, object] = {}

    disabled_skills = []
    if enable_git_master != "true":
        disabled_skills.append("git-master")
    if enable_playwright != "true":
        disabled_skills.append("playwright")
    if enable_frontend_ui_ux != "true":
        disabled_skills.append("frontend-ui-ux")

    if disabled_skills:
        config["disabled_skills"] = disabled_skills

    git_master = {}
    if commit_footer is not None:
        git_master["commit_footer"] = commit_footer.lower() == "true"
    if include_co_authored_by is not None:
        git_master["include_co_authored_by"] = include_co_authored_by.lower() == "true"

    if git_master:
        config["git_master"] = git_master

    return config


def merge_configs(base: dict, override: dict) -> dict:
    merged = base.copy()
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = merge_configs(merged[key], value)
        else:
            merged[key] = value
    return merged


def registry_package_name(spec: str) -> str | None:
    match = re.fullmatch(
        r"((?:@[a-zA-Z0-9._-]+/)?[a-zA-Z0-9._-]+)"
        r"(?:@([a-zA-Z0-9.+_~^<>=*| -]*))?",
        spec,
    )
    if not match:
        return None

    name, version = match.groups()
    # Bare tarball filenames and named tarball specs are local files in npm.
    file_spec = version if version is not None else name
    if name.startswith((".", "_")):
        return None
    if not file_spec.startswith("@") and (
        file_spec.startswith(".")
        or file_spec.lower().endswith((".tgz", ".tar.gz", ".tar"))
    ):
        return None
    return name


def pin_omo_plugin(config: dict, version: str | None) -> dict:
    if not version or not isinstance(config.get("plugin"), list):
        return config

    pinned_plugins = []
    package_version = version.removeprefix("v")
    for entry in config["plugin"]:
        name = registry_package_name(entry) if isinstance(entry, str) else None
        if name in {"oh-my-opencode", "oh-my-openagent"}:
            entry = f"{name}@{package_version}"
        pinned_plugins.append(entry)
    return {**config, "plugin": pinned_plugins}


def restore_plugin_specs() -> None:
    directory = Path.home() / ".config" / "opencode"
    target = directory / "opencode.json"
    source = directory / "dobbyphus-plugins.json"
    if not target.exists() or not source.exists():
        return
    config = read_json_object(target)
    config["plugin"] = read_json_object(source)["plugin"]
    target.write_text(json.dumps(config, indent=2))


def preinstall_plugins(config: dict, runtime_dir: Path) -> dict:
    plugins = config.get("plugin", [])
    specs = [entry if isinstance(entry, str) else entry[0] for entry in plugins]
    names = [registry_package_name(spec) for spec in specs]
    packages = [spec for spec, name in zip(specs, names) if name is not None]
    if packages:
        cache = runtime_dir / "cache"
        try:
            subprocess.run(
                [
                    "bun",
                    "add",
                    "--cwd",
                    str(runtime_dir),
                    "--exact",
                    "--ignore-scripts",
                    "--cache-dir",
                    str(cache),
                    "--",
                    *packages,
                ],
                check=True,
            )
        finally:
            if cache.exists():
                shutil.rmtree(cache)
    localized = []
    for entry, name in zip(plugins, names):
        if name is not None:
            local = (runtime_dir / "node_modules" / name).as_uri()
            entry = local if isinstance(entry, str) else [local, *entry[1:]]
        localized.append(entry)
    return {**config, "plugin": localized}


def main():
    anthropic_key = os.environ.get("ANTHROPIC_API_KEY")
    openai_key = os.environ.get("OPENAI_API_KEY")
    gemini_key = os.environ.get("GEMINI_API_KEY")
    auth_json = os.environ.get("AUTH_JSON")
    if auth_json is not None and not auth_json.strip():
        auth_json = None
    config_json = os.environ.get("CONFIG_JSON")
    omo_version = os.environ.get("OH_MY_OPENCODE_VERSION")
    enabled_providers = os.environ.get("ENABLED_PROVIDERS")
    disabled_providers = os.environ.get("DISABLED_PROVIDERS")
    provider_settings = {
        "provider_anthropic": os.environ.get("PROVIDER_ANTHROPIC"),
        "provider_openai": os.environ.get("PROVIDER_OPENAI"),
        "provider_google": os.environ.get("PROVIDER_GOOGLE"),
        "provider_copilot": os.environ.get("PROVIDER_COPILOT"),
        "provider_opencode_zen": os.environ.get("PROVIDER_OPENCODE_ZEN"),
        "provider_zai_coding_plan": os.environ.get("PROVIDER_ZAI_CODING_PLAN"),
        "provider_kimi_for_coding": os.environ.get("PROVIDER_KIMI_FOR_CODING"),
        "provider_opencode_go": os.environ.get("PROVIDER_OPENCODE_GO"),
    }
    omo_config_json = os.environ.get("OMO_CONFIG_JSON")
    primary_override = os.environ.get("PRIMARY_MODEL")
    if primary_override is not None and not primary_override.strip():
        primary_override = None
    commit_footer = os.environ.get("COMMIT_FOOTER")
    include_co_authored_by = os.environ.get("INCLUDE_CO_AUTHORED_BY")
    enable_git_master = os.environ.get("SKILL_ENABLE_GIT_MASTER")
    enable_playwright = os.environ.get("SKILL_ENABLE_PLAYWRIGHT")
    enable_frontend_ui_ux = os.environ.get("SKILL_ENABLE_FRONTEND_UI_UX")

    native_dir = os.environ.get("DOBBYPHUS_NATIVE_DIR")
    home = Path(native_dir) if native_dir else Path.home()
    auth_dir = home / ".local" / "share" / "opencode"
    auth_dir.mkdir(parents=True, exist_ok=True)
    auth_file = auth_dir / "auth.json"

    auth_json_provided = auth_json is not None
    try:
        auth = build_auth(anthropic_key, openai_key, gemini_key, auth_json)
    except (TypeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    if auth_json_provided or auth:
        auth_file.write_text(json.dumps(auth, indent=2))
    if auth_file.exists():
        auth_file.chmod(0o600)

    config_dir = home / ".config" / "opencode"
    config_dir.mkdir(parents=True, exist_ok=True)
    config_file = config_dir / "opencode.json"
    omo_file = config_dir / "oh-my-openagent.json"
    legacy_omo_file = config_dir / "oh-my-opencode.json"

    override_config = {}
    try:
        if config_json:
            override_config = parse_json_object(config_json, "CONFIG_JSON")
        provider_overrides = build_provider_overrides(
            enabled_providers,
            disabled_providers,
            provider_settings,
        )
    except (TypeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    try:
        base_config = read_json_object(config_file) if config_file.exists() else {}
    except (TypeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    if provider_overrides:
        override_config = merge_configs(override_config, provider_overrides)

    merged_config = (
        base_config if native_dir else pin_omo_plugin(base_config, omo_version)
    )
    if primary_override:
        merged_config = merge_configs(merged_config, {"model": primary_override})
    if override_config:
        merged_config = merge_configs(merged_config, override_config)
    if native_dir:
        config_file.write_text(json.dumps(merged_config, indent=2))
        return

    runtime_dir = os.environ.get("DOBBYPHUS_RUNTIME_DIR")
    if runtime_dir:
        (config_dir / "dobbyphus-plugins.json").write_text(
            json.dumps({"plugin": merged_config.get("plugin", [])}, indent=2)
        )
    runtime_config = (
        preinstall_plugins(merged_config, Path(runtime_dir))
        if runtime_dir
        else merged_config
    )
    config_file.write_text(json.dumps(runtime_config, indent=2))

    omo5 = (omo_config.omo_major_version(omo_version) or 0) >= 5
    plugins = merged_config.get("plugin", [])
    plugin_packages = {
        entry.split("@", 1)[0] for entry in plugins if isinstance(entry, str)
    }
    omo_packages = plugin_packages & {"oh-my-openagent", "oh-my-opencode"}
    if omo5:
        omo_file = omo_config.user_config_path()
    elif (
        "oh-my-opencode" in plugin_packages and "oh-my-openagent" not in plugin_packages
    ) or (not omo_packages and not omo_file.exists() and legacy_omo_file.exists()):
        omo_file = legacy_omo_file

    omo_defaults = generate_omo_config(
        commit_footer,
        include_co_authored_by,
        enable_git_master,
        enable_playwright,
        enable_frontend_ui_ux,
    )

    if omo5 and "frontend-ui-ux" in omo_defaults.get("disabled_skills", []):
        omo_defaults["disabled_skills"].append("frontend")

    try:
        if omo5:
            omo_document = omo_config.read_jsonc(omo_file)
            omo_base = omo_document.get(omo_config.OPENCODE_BLOCK, {})
        else:
            omo_base = read_json_object(omo_file) if omo_file.exists() else {}
    except (OSError, TypeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    merged_omo = merge_configs(omo_base, omo_defaults)

    if omo_config_json:
        try:
            omo_override = parse_json_object(omo_config_json, "OMO_CONFIG_JSON")
        except (TypeError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            sys.exit(1)
        if omo5:
            merged_omo = omo_config.drop_replaced_models(merged_omo, omo_override)
        merged_omo = merge_configs(merged_omo, omo_override)

    if omo5:
        omo_config.write_config(
            omo_file, {**omo_document, omo_config.OPENCODE_BLOCK: merged_omo}
        )
    else:
        omo_file.write_text(json.dumps(merged_omo, indent=2))

    print(f"Generated auth: {auth_file}")
    print(f"Generated opencode config: {config_file}")
    print(f"Generated config: {omo_file}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--restore-plugins"]:
        restore_plugin_specs()
    else:
        main()
