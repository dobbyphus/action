"""Exercise the saved-layer boundary, including deleted lower-layer content."""

import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

CPAN_PATH = "usr/share/perl/5.36.0/CPAN.pm"
CPAN_EXAMPLE = b"  o conf urllist unshift http://cpan.dev.local/CPAN\n"


@pytest.mark.parametrize(
    ("path", "content", "secret"),
    [
        ("secret", b"public data", False),
        ("secret", b"ghp_" + b"x" * 40, True),
        (CPAN_PATH, CPAN_EXAMPLE, False),
        (CPAN_PATH, CPAN_EXAMPLE + b"ghp_" + b"x" * 40, True),
        (CPAN_PATH, b"http://private.corp/config", True),
        ("other.pm", CPAN_EXAMPLE, True),
        (
            CPAN_PATH,
            CPAN_EXAMPLE
            + b"-----BEGIN PRIVATE KEY-----\n"
            + b"A" * 80
            + b"\n-----END PRIVATE KEY-----",
            True,
        ),
        ("auth.json", b"{}", True),
    ],
)
def test_saved_layers(tmp_path, path, content, secret):
    archive_path = tmp_path / "saved.tar"
    with tarfile.open(archive_path, "w") as archive:
        data = json.dumps([{"Layers": ["lower/layer.tar", "upper/layer.tar"]}]).encode()
        item = tarfile.TarInfo("manifest.json")
        item.size = len(data)
        archive.addfile(item, io.BytesIO(data))
        for name, payload in [
            ("lower/layer.tar", content),
            ("upper/layer.tar", b""),
        ]:
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w") as layer:
                item = tarfile.TarInfo(".wh.secret" if not payload else path)
                item.size = len(payload)
                layer.addfile(item, io.BytesIO(payload))
            item = tarfile.TarInfo(name)
            item.size = len(data.getvalue())
            archive.addfile(item, io.BytesIO(data.getvalue()))
    docker = tmp_path / "docker"
    docker.write_text(
        f'#!/bin/sh\nif [ "$1" = inspect ]; then echo "[]"; else cat "{archive_path}"; fi\n'
    )
    docker.chmod(0o755)
    script = Path(__file__).parents[1] / "runtime/check-layers.py"
    result = subprocess.run(
        [sys.executable, str(script), "fixture"],
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        check=False,
        capture_output=True,
        text=True,
    )
    assert (result.returncode != 0) == secret
    assert ("Forbidden layer" if secret else "2 layers") in (
        result.stdout + result.stderr
    )
