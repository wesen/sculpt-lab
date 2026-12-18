#!/usr/bin/env python3
"""Loopback-only browser fixture for a QEMU user-network guest."""

import argparse
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import count
from pathlib import Path
from string import Template


HERE = Path(__file__).resolve().parent
PAGE = Template((HERE / "index.html").read_text())
ASSETS = {
    "/style.css": ("text/css", (HERE / "style.css").read_bytes()),
    "/check.js": ("text/javascript", (HERE / "check.js").read_bytes()),
}
# A single public marker selects page text. It confers no access or identity.
MARKER = "sculpt_fixture"
SET_MARKER = "sculpt_fixture=present; Path=/; HttpOnly; SameSite=Strict"
CLEAR_MARKER = "sculpt_fixture=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src data:; "
       "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Do not record request lines, headers, client details or invalid data.
        pass

    def send_error(self, code, message=None, explain=None):
        self.reply(code)

    def reply(self, code, body=b"", kind="text/plain", *, marker=None):
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        if marker is not None:
            self.send_header("Location", "/")
            self.send_header("Set-Cookie", marker)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") not in self.server.hosts:
            return self.reply(400)
        if self.path in ASSETS:
            kind, data = ASSETS[self.path]
            return self.reply(200, data, kind)
        if self.path == "/ping":
            return self.reply(200, str(next(self.server.sequence)).encode())
        if self.path != "/":
            return self.reply(404)
        try:
            marker = SimpleCookie(self.headers.get("Cookie", "")).get(MARKER)
        except CookieError:
            marker = None
        active = marker is not None and marker.value == "present"
        page = PAGE.substitute(
            state="active" if active else "inactive",
            status="Signed in" if active else "Signed out",
            marker="Present" if active else "Absent",
            operation="logout" if active else "sign-in",
            button="Sign out" if active else "Sign in as Demo visitor",
            number=next(self.server.sequence),
        )
        self.reply(200, page.encode(), "text/html")

    def do_POST(self):
        host = self.headers.get("Host")
        if host not in self.server.hosts or self.headers.get("Origin") != "http://" + host:
            return self.reply(403)
        # The page submits an empty form. No account input, request body,
        # client identifier or arbitrary URL is needed by the fixture.
        if "Transfer-Encoding" in self.headers or self.headers.get("Content-Length") != "0":
            return self.reply(400)
        if self.path == "/sign-in":
            return self.reply(303, marker=SET_MARKER)
        if self.path == "/logout":
            return self.reply(303, marker=CLEAR_MARKER)
        self.reply(404)


class Fixture(ThreadingHTTPServer):
    def __init__(self, port=0):
        super().__init__(("127.0.0.1", port), Handler)
        self.hosts = (f"127.0.0.1:{self.server_port}", f"10.0.2.2:{self.server_port}")
        self.sequence = count(1)

    def handle_error(self, request, client_address):
        # A disconnected guest must not cause socketserver to log an address.
        print("Local request interrupted", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=0, help="host port, assigned by the OS by default")
    with Fixture(cli.parse_args().port) as server:
        print("Host", f"http://{server.hosts[0]}/", flush=True)
        print("QEMU guest", f"http://{server.hosts[1]}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
