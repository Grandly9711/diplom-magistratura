#!/usr/bin/env python3
"""Keep the original terminal viewer command available for existing scripts."""

import runpy
from pathlib import Path


if __name__ == "__main__":
    launcher = runpy.run_path(str(Path(__file__).with_name("negnu.py")))
    raise SystemExit(launcher["main"]())
