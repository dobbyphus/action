#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
image=${1:-lambdaphus-runtime:test}
docker build --no-cache --platform linux/amd64 \
  --build-arg BASE="$(jq -r .base runtime/manifest.json)" \
  --build-arg SNAPSHOT="$(jq -r .snapshot runtime/manifest.json)" \
  --build-arg PACKAGES="$(jq -r '.packages | join(" ")' runtime/manifest.json)" \
  -t "$image" runtime
docker image inspect "$image" --format 'image={{.Id}} platform={{.Os}}/{{.Architecture}}'
python3 runtime/check-layers.py "$image"
bash scripts/runtime-smoke.sh "$image"
