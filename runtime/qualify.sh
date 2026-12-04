#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
image=${1:-lambdaphus-runtime:test}
build_args=(
  --platform linux/amd64
  --build-arg BASE="$(jq -r .base runtime/manifest.json)"
  --build-arg SNAPSHOT="$(jq -r .snapshot runtime/manifest.json)"
  --build-arg PACKAGES="$(jq -r '.packages | join(" ")' runtime/manifest.json)"
)
docker build --no-cache "${build_args[@]}" -t "$image" runtime
docker build "${build_args[@]}" --target system -t "$image-system" runtime
docker image inspect "$image" --format 'image={{.Id}} platform={{.Os}}/{{.Architecture}}'
python3 runtime/check-layers.py "$image" "$image-system"
bash scripts/runtime-smoke.sh "$image"
