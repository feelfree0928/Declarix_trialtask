"""Extract the embedded XML from an ANAF D300 PDF using only the standard library.

ANAF forms are XFA PDFs. They embed the declaration XML inside FlateDecode-compressed
content streams. There are two relevant XML payloads:

  * the "saved" format  -> a clean <declaratie300 ... R5_1_1="..." R5_1_2="..."> element
  * the "export" format -> the XFA datasets tree (.../comert/r5_1/<c2>/<c3>)

We inflate every stream, then return the most useful XML payload found. The "saved"
declaratie300 blob is preferred because it is the smallest and unambiguous; the XFA
datasets tree is used as a fallback. Both carry the same Row 5.1 values.
"""

from __future__ import annotations

import re
import zlib

# Matches `stream\r?\n ... \r?\nendstream` non-greedily. PDF spec allows the EOL after
# `stream` to be either \n or \r\n; the bytes before `endstream` are part of the data,
# so we only trim a single trailing EOL.
_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)


def _inflate(raw: bytes) -> bytes | None:
    """Best-effort zlib inflate of a single PDF stream body; None if not deflate data."""
    for candidate in (raw, raw.lstrip(b"\r\n")):
        try:
            return zlib.decompress(candidate)
        except zlib.error:
            continue
    return None


def iter_embedded_xml(pdf_bytes: bytes) -> list[str]:
    """Return every inflated stream that looks like XML text, decoded as UTF-8."""
    payloads: list[str] = []
    for match in _STREAM_RE.findall(pdf_bytes):
        data = _inflate(match)
        if data is None:
            # Some streams are stored uncompressed; keep them if they look like XML.
            data = match if b"<" in match[:64] else None
        if data is None:
            continue
        if b"<declaratie300" in data or b"<xfa:datasets" in data or b"<form1" in data:
            payloads.append(data.decode("utf-8", "replace"))
    return payloads


def extract_d300_xml(pdf_bytes: bytes) -> str:
    """Extract the best D300 XML payload from a PDF.

    Prefers the saved-format <declaratie300> blob, falling back to the XFA datasets
    tree (export format). Raises ValueError if no D300 XML is present.
    """
    payloads = iter_embedded_xml(pdf_bytes)

    # 1) Prefer a payload that contains the clean saved-format root.
    for xml in payloads:
        if "<declaratie300" in xml:
            start = xml.index("<declaratie300")
            return xml[start:]

    # 2) Fall back to the XFA datasets (export format) tree.
    for xml in payloads:
        if "<xfa:datasets" in xml or "<form1" in xml:
            return xml

    raise ValueError("No embedded D300 XML found in PDF (no declaratie300 or XFA datasets).")
