"""Every rejected proxy method must be visible to the egress gate."""

import http.client
import http.server
import runpy
import threading
from pathlib import Path

import pytest


@pytest.mark.parametrize("method", ["GET", "CONNECT", "POST", "PUT", "PATCH", "CUSTOM"])
def test_rejected_methods_are_audited(method, capsys):
    proxy = runpy.run_path(str(Path(__file__).parents[1] / "runtime/proxy.py"))["Proxy"]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), proxy)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    client = http.client.HTTPConnection(*server.server_address, timeout=5)
    try:
        client.request(method, "http://denied.invalid/path?secret=do-not-log")
        response = client.getresponse()
        assert response.status in (403, 501)
        response.read()
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    audit = capsys.readouterr().out
    assert "DENIED http://denied.invalid/path\n" in audit
    assert "do-not-log" not in audit
