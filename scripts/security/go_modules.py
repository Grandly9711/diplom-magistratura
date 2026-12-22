"""Locate NeGNU SHUE Go modules shipped or used for conformance, including nested commands."""


def go_modules(root):
    """Return module directories in deterministic order for the local and periodic scanners."""
    modules = [root]
    for area in ("cmd", "internal", "conformance"):
        modules.extend(path.parent for path in sorted((root / area).rglob("go.mod"))
                       if not {"testdata", "vendor"}.intersection(path.relative_to(root).parts))
    return modules
