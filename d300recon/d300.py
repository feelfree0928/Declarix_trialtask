"""Extract D300 Row 5.1 (Base, VAT) from the declaration XML.

Two equivalent export schemas exist (brief 4.4):

  * Saved format:  Base = /declaratie300/@R5_1_1 ; VAT = /declaratie300/@R5_1_2
  * Export format: Base = .../comert/r5_1/c2     ; VAT = .../comert/r5_1/c3

Both are matched namespace-agnostically by local name.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from xml.etree.ElementTree import Element, fromstring

from .xmlutil import child_text, first_child, local, to_decimal


@dataclass(frozen=True)
class D300Row51:
    base: Decimal
    vat: Decimal


def _find_first(root: Element, name: str) -> Element | None:
    """Depth-first search for the first element with the given local name."""
    if local(root.tag) == name:
        return root
    for el in root.iter():
        if local(el.tag) == name:
            return el
    return None


def parse_d300_row51(xml_str: str) -> D300Row51:
    """Parse Row 5.1 Base/VAT from either the saved or export D300 schema."""
    root = fromstring(xml_str.encode("utf-8") if isinstance(xml_str, str) else xml_str)

    # Saved format: attributes on the <declaratie300> element.
    decl = _find_first(root, "declaratie300")
    if decl is not None and ("R5_1_1" in decl.attrib or "R5_1_2" in decl.attrib):
        return D300Row51(
            base=to_decimal(decl.attrib.get("R5_1_1")),
            vat=to_decimal(decl.attrib.get("R5_1_2")),
        )

    # Export format: <r5_1><c2>base</c2><c3>vat</c3></r5_1>
    r51 = _find_first(root, "r5_1")
    if r51 is not None:
        return D300Row51(
            base=to_decimal(child_text(r51, "c2")),
            vat=to_decimal(child_text(r51, "c3")),
        )

    raise ValueError("D300 Row 5.1 not found (neither declaratie300 attributes nor r5_1 element).")


def extract_period(xml_str: str) -> str | None:
    """Return the reporting period as YYYY.MM from D300 XML, or None."""
    root = fromstring(xml_str.encode("utf-8") if isinstance(xml_str, str) else xml_str)

    decl = _find_first(root, "declaratie300")
    if decl is not None:
        an = decl.attrib.get("an")
        luna = decl.attrib.get("luna")
        if an and luna:
            return f"{int(an):04d}.{int(luna):02d}"

    # Export format fallback: look for an_r / luna_r (or an / luna) leaf elements.
    an_el = _find_first(root, "an_r") or _find_first(root, "an")
    luna_el = _find_first(root, "luna_r") or _find_first(root, "luna")
    if an_el is not None and luna_el is not None and an_el.text and luna_el.text:
        try:
            return f"{int(an_el.text.strip()):04d}.{int(luna_el.text.strip()):02d}"
        except ValueError:
            return None
    return None
