"""Local reference server for the large-file (upload + analyse) flow with a two-phase
progress bar. Run it, open the page, and upload a SAF-T (e.g. SAFT_TEST_LARGE_6MB.xml) and
the D300 PDF to watch the upload bar then the analysis bar.

    python webapp_large.py                         # http://127.0.0.1:8001

This is the *reference implementation* of the production design: it exercises the exact same
`d300recon.worker.run_job` and `d300recon.jobs` code that the container worker runs. The only
things that change in production are the transport adapters (browser PUTs straight to object
storage; the store is KV-backed; the worker is triggered by a queue). See docs/LARGE_FILES.md.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from d300recon import largeview
from d300recon.jobs import InMemoryJobStore
from d300recon.worker import run_job

HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8001"))
_CHUNK = 1024 * 1024  # stream uploads to disk 1 MB at a time (never buffer the whole file)

STORE = InMemoryJobStore()
UPLOAD_DIR = tempfile.mkdtemp(prefix="d300_uploads_")


class Handler(BaseHTTPRequestHandler):
    server_version = "D300ReconLarge/1.0"

    # ----------------------------------------------------------------- helpers
    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _html(self, status: int, payload: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _query(self) -> dict[str, str]:
        q = parse_qs(urlparse(self.path).query)
        return {k: v[0] for k, v in q.items()}

    # ----------------------------------------------------------------- routes
    def do_GET(self):  # noqa: N802
        route = urlparse(self.path).path
        if route in ("/", "/index.html"):
            self._html(200, largeview.page())
        elif route == "/api/status":
            job = STORE.get(self._query().get("job", ""))
            if job is None:
                self._json(404, {"error": "unknown job"})
                return
            if job.get("phase") == "done" and job.get("result"):
                job = dict(job)
                job["result_html"] = largeview.render_result_from_dict(job["result"])
            self._json(200, job)
        else:
            self._html(404, b"Not found")

    def do_POST(self):  # noqa: N802
        route = urlparse(self.path).path
        if route == "/api/create":
            self._json(200, {"job": STORE.create()})
        elif route == "/api/analyze":
            job_id = self._query().get("job", "")
            paths = STORE.paths(job_id)
            if STORE.get(job_id) is None or len(paths) != 2:
                self._json(400, {"error": "need exactly two uploaded files"})
                return
            threading.Thread(
                target=run_job, args=(STORE, job_id, paths[0], paths[1]), daemon=True
            ).start()
            self._json(202, {"status": "started"})
        else:
            self._html(404, b"Not found")

    def do_PUT(self):  # noqa: N802
        if urlparse(self.path).path != "/api/upload":
            self._html(404, b"Not found")
            return
        q = self._query()
        job_id, slot = q.get("job", ""), q.get("slot", "")
        if STORE.get(job_id) is None or not slot.isdigit():
            self._json(400, {"error": "bad job/slot"})
            return

        # Stream the raw request body to a temp file, never holding it all in memory.
        dest = os.path.join(UPLOAD_DIR, f"{job_id}_{slot}.bin")
        remaining = int(self.headers.get("Content-Length", "0"))
        with open(dest, "wb") as fh:
            while remaining > 0:
                chunk = self.rfile.read(min(_CHUNK, remaining))
                if not chunk:
                    break
                fh.write(chunk)
                remaining -= len(chunk)
        STORE.set_path(job_id, int(slot), dest)
        self._json(200, {"status": "ok", "bytes": os.path.getsize(dest)})

    def log_message(self, *args):  # quieter console
        return


def main() -> int:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Large-file reconciliation UI at http://{HOST}:{PORT}  (Ctrl+C to stop)")
    print(f"Upload scratch dir: {UPLOAD_DIR}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
