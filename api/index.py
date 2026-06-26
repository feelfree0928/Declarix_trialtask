"""Vercel Python serverless entry point.

Vercel's Python runtime invokes a class named `handler` (subclass of BaseHTTPRequestHandler)
once per HTTP request. We reuse the exact same presentation layer as the local server, so the
hosted UI is identical. The engine processes uploads in memory (Vercel's filesystem is
ephemeral), which suits this workload.
"""

from __future__ import annotations

import os
import sys
from http.server import BaseHTTPRequestHandler

# Make the project-root `d300recon` package importable from inside api/.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from d300recon.webview import handle_get, handle_post  # noqa: E402


class handler(BaseHTTPRequestHandler):  # noqa: N801 (name required by Vercel)
    def _send_html(self, status: int, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):  # noqa: N802
        status, payload = handle_get(self.path)
        self._send_html(status, payload)

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        xhr = "xhr=1" in self.path or self.headers.get("X-Requested-With") == "XMLHttpRequest"
        status, payload = handle_post(body, self.headers.get("Content-Type", ""), xhr)
        self._send_html(status, payload)

    def log_message(self, *args):
        return
