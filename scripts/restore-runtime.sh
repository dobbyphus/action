#!/bin/bash
set -euo pipefail

CONFIG_DIR="$HOME/.config/opencode"
runtime_dir="${DOBBYPHUS_RUNTIME_DIR:-}"

if [[ "${1:-}" == "--cleanup" ]]; then
  native_dir="${DOBBYPHUS_NATIVE_DIR:-}"
  if [[ -n "$native_dir" ]]; then
    if [[ "${native_dir%/*}" != "$RUNNER_TEMP" ||
      ! "${native_dir##*/}" =~ ^dobbyphus\.[a-zA-Z0-9]{6}$ || -L "$native_dir" ]]; then
      echo "Refusing to clean up an unexpected native OpenCode directory" >&2
      exit 1
    fi
    rm -rf -- "$native_dir"
    exit 0
  fi
  [[ -n "$runtime_dir" ]] || exit 0
  if [[ "${runtime_dir%/*}" != "$CONFIG_DIR" ||
    ! "${runtime_dir##*/}" =~ ^runtime\.[a-zA-Z0-9]{6}$ ||
    -L "$runtime_dir" ]]; then
    echo "Refusing to clean up an unexpected OpenCode runtime path" >&2
    exit 1
  fi
fi

shopt -s nullglob
for path in "$CONFIG_DIR" "$HOME/.opencode" \
  "$CONFIG_DIR"/*.json "$CONFIG_DIR"/*.jsonc \
  "$HOME/.opencode"/*.json "$HOME/.opencode"/*.jsonc; do
  if [[ -e "$path" ]]; then
    chmod u+w "$path"
  fi
done
if ! python3 "$(dirname "$0")/config.py" --restore-plugins; then
  echo "::warning::Could not restore OpenCode plugin specs" >&2
  exit 1
fi

if [[ "${1:-}" == "--cleanup" ]]; then
  for link in "$CONFIG_DIR/node_modules" "$HOME/.opencode/node_modules"; do
    if [[ -L "$link" && "$(readlink "$link")" == "$runtime_dir/node_modules" ]]; then
      rm -- "$link"
    fi
  done
  rm -f -- "$CONFIG_DIR/dobbyphus-plugins.json"
  rm -rf -- "$runtime_dir"
fi
