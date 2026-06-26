"""Plain-text rendering of the reconciliation result (metadata + tables)."""

from __future__ import annotations

from decimal import Decimal

from .reconcile import ReconResult


def _money(value: Decimal) -> str:
    """Format a Decimal with thousands separators; drop trailing .00 for whole amounts."""
    q = value.quantize(Decimal("0.01"))
    if q == q.to_integral_value():
        return f"{int(q):,}"
    return f"{q:,.2f}"


def _table(rows: list[list[str]], headers: list[str], aligns: list[str] | None = None) -> str:
    cols = list(zip(*([headers] + rows))) if rows else [[h] for h in headers]
    widths = [max(len(str(c)) for c in col) for col in cols]
    aligns = aligns or ["<"] * len(headers)

    def fmt_row(cells: list[str]) -> str:
        return " | ".join(
            f"{str(cell):{align}{w}}" for cell, w, align in zip(cells, widths, aligns)
        )

    sep = "-+-".join("-" * w for w in widths)
    lines = [fmt_row(headers), sep]
    lines += [fmt_row(r) for r in rows]
    return "\n".join(lines)


def render_metadata(result: ReconResult) -> str:
    rows = [
        [d.meta.document_type, d.meta.period or "-", d.meta.file_type, d.meta.size, d.name]
        for d in result.docs
    ]
    headers = ["Document type", "Period", "File type", "Size", "Source name"]
    return _table(rows, headers)


def render_reconciliation(result: ReconResult) -> str:
    rows = [
        ["D300 (extracted)", _money(result.d300_base), _money(result.d300_vat)],
        ["SAF-T (calculated)", _money(result.saft.total_base), _money(result.saft.total_vat)],
        ["Difference (absolute)", _money(result.base_difference), _money(result.vat_difference)],
    ]
    headers = ["Source", "Base", "VAT"]
    return _table(rows, headers, aligns=["<", ">", ">"])


def render_breakdown(result: ReconResult) -> str:
    rows = []
    for code in sorted(result.saft.per_taxcode):
        b = result.saft.per_taxcode[code]
        rows.append([code, _money(b["base"]), _money(b["vat"])])
    rows.append(["TOTAL", _money(result.saft.total_base), _money(result.saft.total_vat)])
    headers = ["TaxCode", "Base", "VAT"]
    return _table(rows, headers, aligns=["<", ">", ">"])


def render_report(result: ReconResult) -> str:
    parts = [
        "=== Document metadata ===",
        render_metadata(result),
        "",
        "=== Reconciliation: D300 Row 5.1 (Intra-Community acquisitions, reverse charge) ===",
        render_reconciliation(result),
        "",
        "=== SAF-T per-TaxCode breakdown (PurchaseInvoices) ===",
        render_breakdown(result),
    ]
    return "\n".join(parts)
