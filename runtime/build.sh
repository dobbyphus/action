#!/bin/bash
set -euo pipefail
mkdir bin
for name in bun opencode; do
  curl -fsSL "$(jq -r ".$name.url" manifest.json)" -o /tmp/asset
  echo "$(jq -r ".$name.sha256" manifest.json)  /tmp/asset" | sha256sum -c -
  if [[ "$name" == bun ]]; then
    unzip -q /tmp/asset -d /tmp/bun
    install -m755 /tmp/bun/bun-linux-x64-baseline/bun bin/bun
  else
    tar -xzf /tmp/asset -C bin
  fi
done
ln -s /opt/lambdaphus/bin/bun bin/node
printf '%s  bun.lock\n' "$(jq -r .lock_sha256 manifest.json)" | sha256sum -c -
bun install --frozen-lockfile --ignore-scripts --network-concurrency 4
export HOME=/tmp/template
mkdir -p "$HOME"
bun node_modules/oh-my-opencode/bin/oh-my-opencode.js install --no-tui \
  --claude=max20 --openai=yes --gemini=no --copilot=no --opencode-zen=no \
  --zai-coding-plan=no --kimi-for-coding=no --opencode-go=no
mkdir templates
cp -a "$HOME/.config" templates/config
cp -a "$HOME/.omo" templates/omo
cp package.json bun.lock templates/config/opencode/
ln -s /opt/lambdaphus/node_modules templates/config/opencode/node_modules
printf "node_modules\npackage.json\nbun.lock\n.gitignore\n" > templates/config/opencode/.gitignore
python3 - <<'PY'
import json,pathlib
p=pathlib.Path('templates/config/opencode/opencode.json')
c=json.loads(p.read_text()); c['plugin']=['/opt/lambdaphus/node_modules/oh-my-openagent/index.js']
p.write_text(json.dumps(c,indent=2)+'\n')
PY
dpkg-query -W -f='${Package}\t${Version}\n' > os-packages.tsv
sha256sum manifest.json bun.lock > inputs.sha256
rm -rf /tmp/* /root/.cache /root/.bun
chmod -R a-w /opt/lambdaphus
