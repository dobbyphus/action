#!/bin/bash
set -euo pipefail
image=${1:?image required}
name="lambdaphus-smoke-$$"
state=$(mktemp -d)
cleanup() {
  docker rm -f "$name" "$name-proxy" >/dev/null 2>&1 || true
  docker network rm "$name-net" >/dev/null 2>&1 || true
  chmod -R u+rwX "$state" 2>/dev/null || true
  rm -rf "$state"
}
trap cleanup EXIT
docker create --name "$name" "$image" >/dev/null
# Defer restoring read-only directory modes until their children are extracted.
docker cp "$name:/opt/lambdaphus/templates/." - |
  tar --no-same-owner --delay-directory-restore -xf - -C "$state"
docker rm "$name" >/dev/null
chmod -R u+rwX,a+rX "$state"
docker network create --internal "$name-net" >/dev/null
docker run -d --name "$name-proxy" --platform linux/amd64 --read-only \
  --network bridge -v "$(pwd)/runtime/proxy.py:/proxy.py:ro" \
  "$image" python3 /proxy.py >/dev/null
docker network connect "$name-net" "$name-proxy"
proxy_ip=$(docker inspect -f "{{(index .NetworkSettings.Networks \"$name-net\").IPAddress}}" "$name-proxy")
# No inherited host environment, credentials, HOME, or writable dependency tree.
# shellcheck disable=SC2016
timeout --signal=TERM --kill-after=5 240 docker run --name "$name" --rm \
  --platform linux/amd64 --read-only --network "$name-net" --cap-drop ALL \
  --security-opt no-new-privileges --tmpfs /tmp:rw,nosuid,size=128m \
  --tmpfs /tmp/home:rw,nosuid,size=512m,uid=10001,gid=10001 \
  -e HTTPS_PROXY="http://$proxy_ip:8080" -e HTTP_PROXY="http://$proxy_ip:8080" \
  -e NO_PROXY=127.0.0.1,localhost -e HOME=/tmp/home -e ANTHROPIC_API_KEY=smoke-placeholder \
  -e OPENAI_API_KEY=smoke-placeholder \
  -v "$state/config:/tmp/home/.config:ro" -v "$state/omo:/tmp/home/.omo:ro" \
  -v "$(pwd):/action:ro" "$image" bash -ec '
    mkdir -p "$HOME"
    for tool in python3 bash git gh jq curl rg tmux timeout stdbuf; do command -v "$tool"; done
    python3 -c "import sys; assert sys.version_info >= (3, 11)"
    test "$(id -u)" != 0
    test ! -w /opt/lambdaphus/node_modules
    cd /opt/lambdaphus
    sha256sum -c inputs.sha256
    test "$(bun --version)" = "$(jq -r .bun.version manifest.json)"
    test "$(opencode --version)" = "$(jq -r .opencode.version manifest.json)"
    bun -e '\''for (const name of ["@opencode-ai/plugin", "oh-my-opencode", "oh-my-openagent"]) {
      const p = await import(name); if (!Object.keys(p).length) throw Error(name);
      const expected = name.startsWith("@") ? require("./manifest.json").opencode.version : require("./manifest.json").omo;
      const version = require(name + "/package.json").version;
      if (version !== expected) throw Error(name + " version mismatch");
      console.log(name, version);
    }'\''
    bash /action/scripts/warmup.sh
  '
docker logs "$name-proxy" > /tmp/lambdaphus-egress.log
cat /tmp/lambdaphus-egress.log
if grep -q DENIED /tmp/lambdaphus-egress.log; then
  echo "Unexpected cold-start egress" >&2
  exit 1
fi
