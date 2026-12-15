#!/usr/bin/env python3
"""Inspect every saved layer, above the trusted OS stage, including subsequently deleted files."""

import json
import re
import subprocess
import sys
import tarfile
import tempfile

patterns = re.compile(
    rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/=\r\n]{64,}-----END"
    rb"|gh[pousr]_[A-Za-z0-9]{36,}"
    rb"|https?://[A-Za-z0-9.-]+\.(?:internal|corp|local)[/:]"
    rb"|/Users/[^/\s]+/(?:Documents|work|\.ssh|\.config)/"
)
image, baseline = json.loads(
    subprocess.check_output(["docker", "inspect", sys.argv[1], sys.argv[2]])
)
if patterns.search(json.dumps(image).encode()):
    raise SystemExit("Forbidden image metadata")
base_layers = baseline["RootFS"]["Layers"]
image_layers = image["RootFS"]["Layers"]
if not base_layers or image_layers[: len(base_layers)] != base_layers:
    raise SystemExit("Image does not extend the trusted system baseline")
with tempfile.TemporaryFile() as saved:
    subprocess.run(["docker", "save", sys.argv[1]], stdout=saved, check=True)
    saved.seek(0)
    with tarfile.open(fileobj=saved) as archive:
        manifest = json.load(archive.extractfile("manifest.json"))
        if len(manifest) != 1 or len(manifest[0]["Layers"]) != len(image_layers):
            raise SystemExit("Saved image layer count differs from inspected image")
        layers = manifest[0]["Layers"][len(base_layers) :]
        if not layers:
            raise SystemExit("No verified layers")
        for name in layers:
            with tarfile.open(fileobj=archive.extractfile(name), mode="r|*") as layer:
                for item in layer:
                    if item.name.rsplit("/", 1)[-1] in {"auth.json", ".env"}:
                        raise SystemExit(f"Forbidden layer file: {item.name}")
                    if item.isfile():
                        data = layer.extractfile(item).read()
                        if patterns.search(data):
                            raise SystemExit(f"Forbidden layer content: {item.name}")
print(f"Layer content check passed: {len(layers)} layers")
