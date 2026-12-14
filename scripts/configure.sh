#!/bin/bash
set -euo pipefail

ACTION_PATH="${ACTION_PATH:-.}"
CONFIG_SCRIPT="$ACTION_PATH/scripts/config.py"

if [[ -n "${DOBBYPHUS_NATIVE_DIR:-}" ]]; then
  exec "$CONFIG_SCRIPT"
fi

"$CONFIG_SCRIPT"

CONFIG_DIR="$HOME/.config/opencode"

if [[ -d "$CONFIG_DIR" ]]; then
  shopt -s nullglob
  for config_file in "$CONFIG_DIR"/*; do
    [[ -f "$config_file" ]] || continue
    echo "==> $config_file"
    cat "$config_file"
    echo
  done
  shopt -u nullglob
fi

for config_file in "$HOME/.omo/omo.jsonc" "$HOME/.omo/omo.json"; do
  if [[ -f "$config_file" ]]; then
    echo "==> $config_file"
    cat "$config_file"
    echo
  fi
done

if [[ -n "${GITHUB_TOKEN:-}" ]]; then
  export GH_TOKEN="$GITHUB_TOKEN"
fi

if [[ -n "${DOBBYPHUS_RUNTIME_DIR:-}" ]]; then
  shopt -s nullglob
  for config_dir in "$CONFIG_DIR" "$HOME/.opencode"; do
    if [[ ! -e "$config_dir/node_modules" || -L "$config_dir/node_modules" ]]; then
      ln -sfn "$DOBBYPHUS_RUNTIME_DIR/node_modules" "$config_dir/node_modules"
    fi
    # OpenCode skips its automatic npm install when the config dir is read-only.
    chmod a-w "$config_dir" "$config_dir"/*.json "$config_dir"/*.jsonc
    if [[ -w "$config_dir" ]]; then
      echo "::warning::OpenCode config remains writable; using the startup install fallback: $config_dir" >&2
      chmod u+w "$config_dir" "$config_dir"/*.json "$config_dir"/*.jsonc
    fi
  done
fi
