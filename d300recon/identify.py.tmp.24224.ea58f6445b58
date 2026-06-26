"""Identify an uploaded document and derive its display metadata (brief section 3).

Document type is detected from CONTENT, not the file name.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from xml.etree.ElementTree import fromstring

from . import d300 as d300mod
from .pdf_extract import extract_d300_xml
from .xmlutil import local

SAFT = "SAFT"
D300 = "D300"


@dataclass(frozen=True)
class DocMeta:
    document_type: str  # "SAFT" | "D300"
    period: str | None  # "YYYY.MM"
    file_type: str      # "pdf" | "xml"
    size: str           # human-readable, e.g. "41.2 KB"
    size_bytes: int


def human_size(num_bytes: int) -> str:
    """Human-readable size in KB / MB (base 1024)."""
    if num_bytes < 1024:
        return f"{num_bytes} B"
    kb = num_bytes / 1024
    if kb < 1024:
        return f"{kb:.1f} KB"
    return f"{kb / 1024:.2f} MB"


def _detect_file_type(raw: bytes) -> str:
    return "pdf" if raw[:5].startswith(b"%PDF") else "xml"


def _saft_period(xml_str: str) -> str | None:
    """YYYY.MM from SAF-T Header/SelectionCriteria/SelectionStartDate (or any date)."""
    root = fromstring(xml_str.encode("utf-8") if isinstance(xml_str, str) else xml_str)
    start = None
    for el in root.iter():
        if local(el.tag) == "SelectionStartDate" and el.text:
            start = el.text.strip()
            break
    if start is None:
        # Fallback: AuditFileDateCreated
        for el in root.iter():
            if local(el.tag) == "AuditFileDateCreated" and el.text:
                start = el.text.strip()
                break
    if start and re.match(r"^\d{4}-\d{2}", start):
        return f"{start[:4]}.{start[5:7]}"
    return None


def _looks_like_saft(text: str) -> bool:
    return ("AuditFile" in text) or ("d406" in text)


def identify(raw: bytes) -> DocMeta:
    """Classify a document and compute its metadata from content."""
    file_type = _detect_file_type(raw)
    size_bytes = len(raw)
    size = human_size(size_bytes)

    if file_type == "pdf":
        # Only the D300 arrives as a PDF; sniff its embedded XML for the period.
        period = None
        try:
            xml = extract_d300_xml(raw)
            period = d300mod.extract_period(xml)
        except Exception:
            period = None
        return DocMeta(D300, period, file_type, size, size_bytes)

    # XML: distinguish SAF-T from a (possibly raw) D300 export.
    text = raw.decode("utf-8", "replace")
    if _looks_like_saft(text):
        return DocMeta(SAFT, _saft_period(text), file_type, size, size_bytes)

    if "declaratie300" in text or "<form1" in text or "<r5_1" in text:
        return DocMeta(D300, d300mod.extract_period(text), file_type, size, size_bytes)

    # Default: treat as SAF-T-style XML.
    return DocMeta(SAFT, _saft_period(text), file_type, size, size_bytes)
