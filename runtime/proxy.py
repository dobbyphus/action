#!/usr/bin/env python3
"""Allow real model metadata only; record and reject every other destination."""

import http.server
import select
import socket


class Proxy(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_CONNECT(self):
        if self.path != "models.dev:443":
            print("DENIED", self.path, flush=True)
            self.send_error(403)
            return
        print("ALLOWED", self.path, flush=True)
        with socket.create_connection(("models.dev", 443), timeout=30) as upstream:
            self.send_response(200)
            self.end_headers()
            sockets = [self.connection, upstream]
            while True:
                ready, _, _ = select.select(sockets, [], [], 30)
                if not ready:
                    return
                for source in ready:
                    data = source.recv(65536)
                    if not data:
                        return
                    (
                        upstream if source is self.connection else self.connection
                    ).sendall(data)

    def do_GET(self):
        print("DENIED", self.path.split("?", 1)[0], flush=True)
        self.send_error(403)


http.server.ThreadingHTTPServer(("0.0.0.0", 8080), Proxy).serve_forever()
