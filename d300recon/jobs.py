"""Job + progress state for the large-file (upload + analyse) flow.

A "job" tracks one reconciliation request through two phases the UI shows progress for:

    uploading  -> the browser is sending bytes to storage (progress is client-side)
    analysing  -> the worker is streaming + parsing the SAF-T (progress is server-side)
    done       -> `result` holds a JSON-serialisable result dict (see worker.analyze)
    error      -> `error` holds a message

`InMemoryJobStore` backs the local demo server (a single process, so a dict + lock is
enough). The production deployment swaps in a KV-backed store with the *same* four methods
(`create` / `get` / `update` / `paths`), because serverless functions are stateless and the
poller and the worker run in different processes. A minimal Upstash-Redis implementation is
shown in docs/LARGE_FILES.md; `worker.run_job` is written against this interface so it runs
unchanged against either store.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any


class InMemoryJobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._paths: dict[str, dict[int, str]] = {}  # job_id -> {slot: temp file path}
        self._lock = threading.Lock()

    def create(self) -> str:
        job_id = uuid.uuid4().hex
        with self._lock:
            self._jobs[job_id] = {
                "id": job_id,
                "phase": "uploading",
                "analyze_pct": 0,
                "message": "",
                "result": None,
                "error": None,
                "updated": time.time(),
            }
            self._paths[job_id] = {}
        return job_id

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job is not None else None

    def update(self, job_id: str, **fields: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.update(fields)
            job["updated"] = time.time()

    # --- upload bookkeeping (local demo only; production uploads go straight to storage) ---
    def set_path(self, job_id: str, slot: int, path: str) -> None:
        with self._lock:
            self._paths.setdefault(job_id, {})[slot] = path

    def paths(self, job_id: str) -> list[str]:
        with self._lock:
            slots = self._paths.get(job_id, {})
            return [slots[k] for k in sorted(slots)]
