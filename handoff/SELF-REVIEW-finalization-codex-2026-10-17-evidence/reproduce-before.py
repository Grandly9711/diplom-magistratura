#!/usr/bin/env python3
"""Reproduce both original findings on frozen sources in an isolated temp tree.

The working repository is not rewound. Copy only reviewed bytes, Go metadata
and the unchanged review runner into /tmp; execute its before phase and delete
the temporary tree. Output must be a new path and remains for later review.
This tests original model behavior, not a historical full repository checkout.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output.resolve()
    if out.exists():
        raise SystemExit("output must not exist")
    frozen = json.loads((HERE / "before.json").read_text())
    original = json.loads((HERE / "review-before/run.json").read_text())
    runner = HERE / "review.py"
    relative = str(runner.relative_to(ROOT))
    runner_sha = hashlib.sha256(runner.read_bytes()).hexdigest()
    assert original["inputs_before"][relative] == runner_sha, "review runner changed"
    with tempfile.TemporaryDirectory(prefix="aprime-original-read-review-") as directory:
        tree = Path(directory)
        for name, digest in frozen["inputs"].items():
            data = (HERE / "before" / (name + ".snapshot")).read_bytes()
            assert hashlib.sha256(data).hexdigest() == digest, name
            target = tree / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        copied = tree / relative
        copied.parent.mkdir(parents=True, exist_ok=True)
        copied.write_bytes(runner.read_bytes())
        (copied.parent / "before.json").write_bytes((HERE / "before.json").read_bytes())
        command = [sys.executable, "-I", "-B", str(copied), "--phase", "before", "--output", str(out)]
        result = subprocess.run(command, cwd=tree, timeout=300)
        assert result.returncode == 0, "original findings did not reproduce"
    (out / "frozen-replay.json").write_text(json.dumps({"accepted": True, "copied_inputs": frozen["inputs"],
        "runner_sha256": runner_sha, "working_sources_edited": False, "temporary_tree_removed": True,
        "subprocess_exit_code": result.returncode}, indent=2) + "\n")


if __name__ == "__main__":
    main()
