#!/usr/bin/env python3
"""Launch the NeGNU SHUE terminal viewer from any working directory.

Resolve the bundled implementation relative to this file. The viewer handles
arguments, standard input and exit status for both current and legacy commands.
"""

import runpy
from pathlib import Path


def main():
    """Run the bundled viewer with the arguments and command name used by the caller."""
    viewer = Path(__file__).resolve().parents[1] / "aprime-tui-cicada" / "aprime_tui.py"
    return runpy.run_path(str(viewer))["run_cli"]()


if __name__ == "__main__":
    raise SystemExit(main())
