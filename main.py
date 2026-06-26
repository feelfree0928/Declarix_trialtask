"""CLI entry point for the D300 Row 5.1 <-> SAF-T reconciliation.

Usage:
    python main.py <fileA> <fileB>

The two files may be given in any order; roles (SAF-T vs D300) are detected from content.
"""

from __future__ import annotations

import sys

from d300recon.reconcile import reconcile
from d300recon.render import render_report


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        prog = "python main.py"
        print(f"Usage: {prog} <saft-or-d300> <saft-or-d300>", file=sys.stderr)
        print("  Provide one SAF-T XML and one D300 PDF/XML (any order).", file=sys.stderr)
        return 2

    files = []
    for path in argv:
        try:
            with open(path, "rb") as fh:
                files.append((path, fh.read()))
        except OSError as exc:
            print(f"error: cannot read {path}: {exc}", file=sys.stderr)
            return 1

    try:
        result = reconcile(files)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(render_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
