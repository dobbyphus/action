#!/usr/bin/env python3
"""Inspect every saved layer, including files deleted by a later layer."""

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
if patterns.search(subprocess.check_output(["docker", "inspect", sys.argv[1]])):
    raise SystemExit("Forbidden image metadata")
with tempfile.TemporaryFile() as saved:
    subprocess.run(["docker", "save", sys.argv[1]], stdout=saved, check=True)
    saved.seek(0)
    with tarfile.open(fileobj=saved) as archive:
        manifest = json.load(archive.extractfile("manifest.json"))
        layers = {name for image in manifest for name in image["Layers"]}
        if not layers:
            raise SystemExit("No verified layers")
        for name in layers:
            with tarfile.open(fileobj=archive.extractfile(name), mode="r|*") as layer:
                for item in layer:
                    if item.name.rsplit("/", 1)[-1] in {"auth.json", ".env"}:
                        raise SystemExit(f"Forbidden layer file: {item.name}")
                    if item.isfile():
                        data = layer.extractfile(item).read()
                        if item.name == "usr/share/perl/5.36.0/CPAN.pm":
                            # CPAN's public manual documents a local mirror example.
                            data = data.replace(
                                b"  o conf urllist unshift http://cpan.dev.local/CPAN\n",
                                b"  o conf urllist unshift http://example.invalid/CPAN\n",
                            )
                        if patterns.search(data):
                            raise SystemExit(f"Forbidden layer content: {item.name}")
print(f"Layer content check passed: {len(layers)} layers")
