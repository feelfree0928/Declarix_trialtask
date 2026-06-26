"""Minimal stdlib-only web UI for the reconciliation (local hosting).

No third-party dependencies. Serves an upload form with two file fields; on POST it runs the
same reconciliation engine used by the CLI and renders HTML tables. The HTML rendering and
multipart parsing live in `d300recon.webview` so the Vercel function (`api/index.py`) shares
identical behaviour.

    python webapp.py                       # http://127.0.0.1:8000
    HOST=0.0.0.0 PORT=9000 python webapp.py # bind all interfaces / custom port

"""

from __future__ import annotations

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from d300recon.webview import handle_get, handle_post

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))


class Handler(BaseHTTPRequestHandler):
    server_version = "D300Recon/1.0"

    def _send_html(self, status: int, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        status, payload = handle_get(self.path)
        self._send_html(status, payload)

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        xhr = "xhr=1" in self.path or self.headers.get("X-Requested-With") == "XMLHttpRequest"
        status, payload = handle_post(body, self.headers.get("Content-Type", ""), xhr)
        self._send_html(status, payload)

    def log_message(self, *args) -> None:  # quieter console
        return


def main() -> int:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Serving reconciliation UI at http://{HOST}:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
