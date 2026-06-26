"""Small namespace-agnostic XML helpers shared by the D300 and SAF-T parsers.

SAF-T files may arrive with a default namespace (<AuditFile xmlns="...">) or a prefix
(<nsSAFT:AuditFile>); both are equivalent. We therefore always match on the *local*
name, never on the raw `{ns}tag` string (brief 4.2).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from xml.etree.ElementTree import Element


def local(tag: str) -> str:
    """Return the local name of an ElementTree tag, stripping any `{namespace}` prefix
    and any `prefix:` form."""
    if "}" in tag:
        tag = tag.rsplit("}", 1)[1]
    if ":" in tag:
        tag = tag.rsplit(":", 1)[1]
    return tag


def children(elem: Element, name: str) -> list[Element]:
    """Direct children of `elem` whose local name == `name`."""
    return [c for c in elem if local(c.tag) == name]


def first_child(elem: Element, name: str) -> Element | None:
    for c in elem:
        if local(c.tag) == name:
            return c
    return None


def child_text(elem: Element, name: str) -> str | None:
    """Text of the first direct child with local name `name`, stripped."""
    c = first_child(elem, name)
    if c is None or c.text is None:
        return None
    return c.text.strip()


def has_descendant(elem: Element, name: str) -> bool:
    """True if any descendant (or direct child) has local name `name`."""
    return any(local(d.tag) == name for d in elem.iter())


def to_decimal(value: str | None) -> Decimal:
    """Parse a numeric string to Decimal, tolerating spaces and thousands separators.

    ANAF amounts use '.' as the decimal separator. We strip spaces/NBSP and any thousands
    grouping (we only ever see plain integers or `x.yy` here, but stay defensive)."""
    if value is None:
        return Decimal("0")
    s = value.strip().replace("\xa0", "").replace(" ", "")
    if not s:
        return Decimal("0")
    # If both separators appear, assume ',' is the thousands separator.
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        # lone comma -> treat as decimal separator
        s = s.replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal("0")
