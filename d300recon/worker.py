"""Transport-agnostic large-file analysis worker.

The SAME `run_job` runs in two places:

  * the local demo server (`webapp_large.py`): a background thread + `InMemoryJobStore`;
  * the production container worker: a queue trigger + a KV-backed store (see
    docs/LARGE_FILES.md).

Only the job store and how the SAF-T bytes arrive differ; the analysis below is identical.
The big SAF-T is streamed from disk (never fully read into RAM); the D300 is a small PDF/XML
read in full. Inputs are classified from their first chunk so the pair is order-independent,
exactly like the synchronous `reconcile`.
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable

from .d300 import parse_d300_row51
from .identify import D300, SAFT, human_size
from .pdf_extract import extract_d300_xml
from .saft import parse_saft_row51_stream

_SNIFF_BYTES = 64 * 1024
_PERIOD_RE = re.compile(r"SelectionStartDate>\s*(\d{4})-(\d{2})")


def _classify(path: str) -> str:
    """Return SAFT or D300 by inspecting only the first chunk of the file (so a
    several-hundred-MB SAF-T is never loaded into memory just to be identified)."""
    with open(path, "rb") as fh:
        head = fh.read(_SNIFF_BYTES)
    if head[:5].startswith(b"%PDF"):
        return D300
    text = head.decode("utf-8", "replace")
    if "AuditFile" in text or "d406" in text:
        return SAFT
    if "declaratie300" in text or "<form1" in text or "<r5_1" in text:
        return D300
    return SAFT  # default: treat unknown XML as SAF-T, mirroring identify()


def _saft_period(path: str) -> str | None:
    with open(path, "rb") as fh:
        head = fh.read(_SNIFF_BYTES).decode("utf-8", "replace")
    m = _PERIOD_RE.search(head)
    return f"{m.group(1)}.{m.group(2)}" if m else None


def analyze(
    path_a: str,
    path_b: str,
    name_a: str = "",
    name_b: str = "",
    on_progress: Callable[[int, int | None], None] | None = None,
) -> dict[str, Any]:
    """Reconcile a (SAF-T, D300) pair given as two file paths, in any order, returning a
    JSON-serialisable result dict. `on_progress(bytes_read, total)` is forwarded from the
    streaming SAF-T parse — the dominant cost for large files."""
    names = {path_a: name_a, path_b: name_b}
    kinds = {path_a: _classify(path_a), path_b: _classify(path_b)}

    saft_path = next((p for p, k in kinds.items() if k == SAFT), None)
    d300_path = next((p for p, k in kinds.items() if k == D300), None)
    if saft_path is None or d300_path is None:
        got = ", ".join(sorted(kinds.values())) or "none"
        raise ValueError(f"Expected one SAF-T and one D300 document; got: {got}.")

    # D300 side: small, read in full.
    with open(d300_path, "rb") as fh:
        d300_raw = fh.read()
    d300_xml = (
        extract_d300_xml(d300_raw)
        if d300_raw[:5].startswith(b"%PDF")
        else d300_raw.decode("utf-8", "replace")
    )
    d300_row = parse_d300_row51(d300_xml)

    # SAF-T side: streamed from disk with progress, flat memory.
    saft_size = os.path.getsize(saft_path)
    saft = parse_saft_row51_stream(saft_path, on_progress=on_progress, total_bytes=saft_size)

    base_diff = abs(saft.total_base - d300_row.base)
    vat_diff = abs(saft.total_vat - d300_row.vat)

    return {
        "docs": [
            {
                "document_type": SAFT,
                "period": _saft_period(saft_path),
                "file_type": "xml",
                "size": human_size(saft_size),
                "name": names.get(saft_path, ""),
            },
            {
                "document_type": D300,
                "period": None,
                "file_type": "pdf" if d300_raw[:5].startswith(b"%PDF") else "xml",
                "size": human_size(len(d300_raw)),
                "name": names.get(d300_path, ""),
            },
        ],
        "d300_base": str(d300_row.base),
        "d300_vat": str(d300_row.vat),
        "saft_total_base": str(saft.total_base),
        "saft_total_vat": str(saft.total_vat),
        "per_taxcode": {
            code: {"base": str(v["base"]), "vat": str(v["vat"])}
            for code, v in saft.per_taxcode.items()
        },
        "base_difference": str(base_diff),
        "vat_difference": str(vat_diff),
    }


def run_job(store, job_id: str, path_a: str, path_b: str) -> None:
    """Analyse the pair and write phase/progress/result to `store`. Any duck-typed store
    exposing `update(job_id, **fields)` works (InMemoryJobStore or a KV-backed store)."""
    try:
        store.update(job_id, phase="analyzing", analyze_pct=0, message="Parsing SAF-T…")

        def _on_progress(done: int, total: int | None) -> None:
            pct = min(99, int(done * 100 / total)) if total else 0
            store.update(job_id, analyze_pct=pct)

        result = analyze(path_a, path_b, on_progress=_on_progress)
        store.update(
            job_id, phase="done", analyze_pct=100, result=result, message="Complete"
        )
    except Exception as exc:  # surface parse/identify errors to the UI
        store.update(job_id, phase="error", error=str(exc))
