#!/usr/bin/env python3
"""Check that slice 7 keeps every mutation anchor of earlier runners usable.

The slice 6 check (anchors6.py), unchanged except these lines; that is the
slice 5 check (anchors5.py) with new names, and that the slice 4 check
(anchors4.py) plus one exclusion, the last sentence below.
As there, the slice 3 check (anchors.py) with one difference: Python files under this
slice's own evidence directory are not earlier runners, so their literals are
reported separately and do not fail the check. Their own anchors are checked
by run-admission7.py itself, which requires a unique match. Since slice 5:
scripts under an exploration/ directory (slice 4's API explorations) are not
mutation runners either; their literals are reported separately as well.

Collects each string literal (12+ characters) from every Python runner under
handoff/ that occurs exactly once in admission_test.go at the base revision:
only such a string can be a replacement anchor, since the runners require a
unique match. Each must still occur exactly once in the working tree. Literals
that occur more often are output diagnostics and are only counted. Run from
the repository root:
    python3 -I -B handoff/B08-admission-7-evidence-claude-2026-10-15/anchors7.py BASE
Prints one line per anchor that changed and exits 1 if any did.
"""

import ast
import subprocess
import sys
from pathlib import Path

SOURCE = "conformance/b08ext/admission_test.go"


def main():
    base = sys.argv[1]
    old = subprocess.check_output(["git", "show", f"{base}:{SOURCE}"], text=True)
    new = Path(SOURCE).read_text()
    anchors = {}
    own = Path(__file__).resolve().parent
    for runner in sorted(Path("handoff").rglob("*.py")):
        if own in runner.resolve().parents or "exploration" in runner.parts:
            continue
        for node in ast.walk(ast.parse(runner.read_text())):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) >= 12:
                if node.value in old:
                    anchors.setdefault(node.value, set()).add(str(runner))
    unique = {a: r for a, r in anchors.items() if old.count(a) == 1}
    changed = 0
    for anchor, runners in sorted(unique.items()):
        if new.count(anchor) != 1:
            changed += 1
            print(f"CHANGED 1 -> {new.count(anchor)}: {anchor!r} in {sorted(runners)}")
    for runner in sorted({p.resolve() for p in [*own.rglob("*.py"), *Path("handoff").rglob("exploration/*.py")]}):
        for node in ast.walk(ast.parse(runner.read_text())):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) >= 12:
                if old.count(node.value) == 1 and new.count(node.value) != 1 and node.value not in unique:
                    print(f"own slice or exploration literal, not an earlier anchor: 1 -> {new.count(node.value)}: {node.value!r} in {runner}")
    print(f"{len(anchors)} runner literals found in {base}:{SOURCE}: {len(unique)} unique (possible anchors), "
          f"{len(anchors) - len(unique)} repeated (diagnostics only); {changed} anchors changed")
    return 1 if changed else 0


if __name__ == "__main__":
    sys.exit(main())
