"""Orchestrate the reconciliation: identify both inputs (order-independent), extract the
D300 Row 5.1 values, compute the SAF-T aggregation, and report the absolute difference.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from . import d300 as d300mod
from .identify import D300, SAFT, DocMeta, identify
from .pdf_extract import extract_d300_xml
from .saft import SaftRow51, parse_saft_row51


@dataclass
class InputDoc:
    name: str
    raw: bytes
    meta: DocMeta


@dataclass
class ReconResult:
    docs: list[InputDoc]
    d300_base: Decimal
    d300_vat: Decimal
    saft: SaftRow51

    @property
    def base_difference(self) -> Decimal:
        return abs(self.saft.total_base - self.d300_base)

    @property
    def vat_difference(self) -> Decimal:
        return abs(self.saft.total_vat - self.d300_vat)


def _xml_text(doc: InputDoc) -> str:
    if doc.meta.file_type == "pdf":
        return extract_d300_xml(doc.raw)
    return doc.raw.decode("utf-8", "replace")


def reconcile(files: list[tuple[str, bytes]]) -> ReconResult:
    """Reconcile a SAF-T XML and a D300 PDF/XML given as (name, bytes) pairs in any order.

    Roles are resolved from content, so argument order does not matter.
    """
    docs = [InputDoc(name=name, raw=raw, meta=identify(raw)) for name, raw in files]

    saft_doc = next((d for d in docs if d.meta.document_type == SAFT), None)
    d300_doc = next((d for d in docs if d.meta.document_type == D300), None)
    if saft_doc is None or d300_doc is None:
        kinds = ", ".join(d.meta.document_type for d in docs)
        raise ValueError(
            f"Expected one SAF-T and one D300 document; got: {kinds or 'none'}."
        )

    d300_row = d300mod.parse_d300_row51(_xml_text(d300_doc))
    saft_row = parse_saft_row51(_xml_text(saft_doc))

    return ReconResult(
        docs=docs,
        d300_base=d300_row.base,
        d300_vat=d300_row.vat,
        saft=saft_row,
    )
