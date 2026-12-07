"""Exercise the saved-layer boundary above the trusted OS image."""

import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("path", "content", "secret"),
    [
        ("public", b"public data", False),
        ("secret", b"ghp_" + b"x" * 40, True),
        ("usr/share/perl/5.36.0/CPAN.pm", b"http://cpan.dev.local/CPAN", True),
        ("config", b"http://private.corp/config", True),
        (
            "key",
            b"-----BEGIN PRIVATE KEY-----\n"
            + b"A" * 80
            + b"\n-----END PRIVATE KEY-----",
            True,
        ),
        ("auth.json", b"{}", True),
        (".env", b"KEY=value", True),
    ],
)
@pytest.mark.parametrize("matching_baseline", [False, True])
def test_saved_layers(tmp_path, path, content, secret, matching_baseline):
    archive_path = tmp_path / "saved.tar"
    names = ["base/layer.tar", "added/layer.tar", "deleted/layer.tar"]
    with tarfile.open(archive_path, "w") as archive:
        data = json.dumps([{"Layers": names}]).encode()
        item = tarfile.TarInfo("manifest.json")
        item.size = len(data)
        archive.addfile(item, io.BytesIO(data))
        for name, filename, payload in [
            (names[0], "usr/lib/distro.so", b"http://example.local/path"),
            (names[1], path, content),
            (names[2], str(Path(path).with_name(".wh." + Path(path).name)), b""),
        ]:
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w") as layer:
                item = tarfile.TarInfo(filename)
                item.size = len(payload)
                layer.addfile(item, io.BytesIO(payload))
            item = tarfile.TarInfo(name)
            item.size = len(data.getvalue())
            archive.addfile(item, io.BytesIO(data.getvalue()))
    inspected = [
        {"RootFS": {"Layers": ["base", "added", "deleted"]}},
        {"RootFS": {"Layers": ["base" if matching_baseline else "unrelated"]}},
    ]
    metadata = tmp_path / "inspect.json"
    metadata.write_text(json.dumps(inspected))
    docker = tmp_path / "docker"
    docker.write_text(
        f'#!/bin/sh\nif [ "$1" = inspect ]; then cat "{metadata}"; '
        f'else cat "{archive_path}"; fi\n'
    )
    docker.chmod(0o755)
    script = Path(__file__).parents[1] / "runtime/check-layers.py"
    result = subprocess.run(
        [sys.executable, str(script), "fixture", "baseline"],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        check=False,
        capture_output=True,
        text=True,
    )
    assert (result.returncode != 0) == (secret or not matching_baseline)
    expected = (
        "trusted system baseline"
        if not matching_baseline
        else "Forbidden layer"
        if secret
        else "2 layers"
    )
    assert expected in result.stdout + result.stderr
