"""Compute D300 Row 5.1 (Base, VAT) from a SAF-T (D406) file, per brief section 4.

Scope: SourceDocuments / PurchaseInvoices ONLY. SalesInvoices and GeneralLedgerEntries
are out of scope. Aggregation rules:

  * Iterate Invoice -> InvoiceLine -> TaxInformation (never NumberOfEntries as a count).
  * Keep only TaxType == 300 lines whose TaxCode is in ROW51_CODES (line-level filter).
  * Base  = TaxInformation/TaxBase if present, else InvoiceLineAmount/Amount (RON Amount).
  * VAT   = TaxInformation/TaxAmount/Amount (RON; TaxAmount is a complex element).
  * Storno/Credit Note rule (EN16931): a Credit Note SUBTRACTS abs(base)/abs(vat);
    an Invoice ADDS with the reported sign.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from decimal import Decimal
from xml.etree.ElementTree import Element, fromstring, iterparse

from .taxcodes import CREDIT_NOTE_TYPES, ROW51_CODES, VAT_TAX_TYPE
from .xmlutil import (
    child_text,
    children,
    first_child,
    has_descendant,
    local,
    to_decimal,
)


@dataclass
class SaftRow51:
    total_base: Decimal = Decimal("0")
    total_vat: Decimal = Decimal("0")
    # code -> {"base": Decimal, "vat": Decimal}
    per_taxcode: dict[str, dict[str, Decimal]] = field(default_factory=dict)

    def _bucket(self, code: str) -> dict[str, Decimal]:
        return self.per_taxcode.setdefault(code, {"base": Decimal("0"), "vat": Decimal("0")})

    def add(self, code: str, base: Decimal, vat: Decimal) -> None:
        self.total_base += base
        self.total_vat += vat
        b = self._bucket(code)
        b["base"] += base
        b["vat"] += vat


def _find_first(root: Element, name: str) -> Element | None:
    for el in root.iter():
        if local(el.tag) == name:
            return el
    return None


def _is_credit_note(invoice: Element) -> bool:
    """A document is a Credit Note if its InvoiceType is in the Credit Note set, OR if it
    carries a <CreditNote> element anywhere within the invoice."""
    inv_type = child_text(invoice, "InvoiceType")
    if inv_type is not None and inv_type.strip() in CREDIT_NOTE_TYPES:
        return True
    return has_descendant(invoice, "CreditNote")


def _line_base(line: Element, tax_info: Element) -> Decimal:
    """Base = TaxInformation/TaxBase if present, else InvoiceLineAmount/Amount (RON)."""
    tax_base = child_text(tax_info, "TaxBase")
    if tax_base is not None and tax_base != "":
        return to_decimal(tax_base)
    line_amount = first_child(line, "InvoiceLineAmount")
    if line_amount is not None:
        # Always the RON <Amount>, never <CurrencyAmount>.
        return to_decimal(child_text(line_amount, "Amount"))
    return Decimal("0")


def _line_vat(tax_info: Element) -> Decimal:
    """VAT = TaxInformation/TaxAmount/Amount (RON). TaxAmount is a complex element."""
    tax_amount = first_child(tax_info, "TaxAmount")
    if tax_amount is not None:
        return to_decimal(child_text(tax_amount, "Amount"))
    return Decimal("0")


def _fold_invoice(result: SaftRow51, invoice: Element) -> None:
    """Apply the Row 5.1 rules for one PurchaseInvoices/Invoice into `result`.

    Shared by the in-memory (`parse_saft_row51`) and streaming
    (`parse_saft_row51_stream`) entry points so both apply byte-for-byte identical
    aggregation: TaxType==300 + Row 5.1 TaxCode filter, RON Amount, credit-note netting."""
    is_credit = _is_credit_note(invoice)
    for line in children(invoice, "InvoiceLine"):
        for tax_info in children(line, "TaxInformation"):
            if child_text(tax_info, "TaxType") != VAT_TAX_TYPE:
                continue
            code = child_text(tax_info, "TaxCode")
            if code not in ROW51_CODES:
                continue

            base = _line_base(line, tax_info)
            vat = _line_vat(tax_info)

            if is_credit:
                base = -abs(base)
                vat = -abs(vat)
            result.add(code, base, vat)


def parse_saft_row51(xml_str: str) -> SaftRow51:
    """Aggregate Row 5.1 Base/VAT over PurchaseInvoices only.

    Loads the whole document into a DOM; suitable for CLI / small files. For
    several-hundred-MB SAF-T use `parse_saft_row51_stream`, which keeps memory flat."""
    root = fromstring(xml_str.encode("utf-8") if isinstance(xml_str, str) else xml_str)

    source_docs = _find_first(root, "SourceDocuments")
    if source_docs is None:
        return SaftRow51()

    purchases = first_child(source_docs, "PurchaseInvoices")
    if purchases is None:
        return SaftRow51()

    result = SaftRow51()
    for invoice in children(purchases, "Invoice"):
        _fold_invoice(result, invoice)

    return result


class _CountingReader:
    """Wrap a binary stream and tally bytes read, so a streaming parser can report how
    far through the input it is without knowing the parser's internal position."""

    def __init__(self, fh) -> None:
        self._fh = fh
        self.count = 0

    def read(self, size: int = -1) -> bytes:
        chunk = self._fh.read(size)
        self.count += len(chunk)
        return chunk

    def close(self) -> None:
        try:
            self._fh.close()
        except Exception:
            pass


def parse_saft_row51_stream(source, on_progress=None, total_bytes=None) -> SaftRow51:
    """Streaming equivalent of `parse_saft_row51` for large SAF-T files.

    `source` is anything `iterparse` accepts: a filesystem path or a binary file-like
    object (e.g. an object-storage download stream). Each Invoice is folded on its `end`
    event and then detached from the tree, so peak memory is O(largest single Invoice
    subtree) — flat and independent of file size (40 invoices or 4 million).

    Scope matches `parse_saft_row51` exactly: only Invoice elements inside
    SourceDocuments/PurchaseInvoices are counted. SalesInvoices / GeneralLedgerEntries
    live in sibling sections, so their Invoice events fire while `purchases` is None and
    are skipped.

    Progress: if `on_progress` is given it is called as `on_progress(bytes_read, total)`
    roughly every 200 invoices and once more at completion. `total` is the file size when
    `source` is a path, otherwise the caller-supplied `total_bytes` (e.g. a Content-Length
    / Blob size), or None when unknown. The reported percentage is capped at 99 until the
    parse actually finishes, so a UI never shows 100% before the result is ready."""
    opened = None
    if isinstance(source, (str, bytes, os.PathLike)):
        opened = open(source, "rb")
        stream = opened
        if total_bytes is None:
            try:
                total_bytes = os.path.getsize(source)
            except OSError:
                total_bytes = None
    else:
        stream = source

    reader = _CountingReader(stream)
    result = SaftRow51()
    purchases: Element | None = None
    seen = 0
    last_pct = -1

    def _report(final: bool = False) -> None:
        nonlocal last_pct
        if on_progress is None:
            return
        if final:
            on_progress(total_bytes if total_bytes else reader.count, total_bytes)
            return
        if total_bytes:
            pct = min(99, int(reader.count * 100 / total_bytes))
            if pct == last_pct:
                return
            last_pct = pct
        on_progress(reader.count, total_bytes)

    try:
        for event, elem in iterparse(reader, events=("start", "end")):
            name = local(elem.tag)
            if event == "start":
                if name == "PurchaseInvoices":
                    purchases = elem
            elif name == "Invoice" and purchases is not None:
                _fold_invoice(result, elem)
                # Drop the now-processed subtree so memory stays flat across millions of rows.
                elem.clear()
                try:
                    purchases.remove(elem)
                except ValueError:
                    pass
                seen += 1
                if seen % 200 == 0:
                    _report()
            elif name == "PurchaseInvoices":
                purchases = None
    finally:
        if opened is not None:
            opened.close()

    _report(final=True)
    return result
