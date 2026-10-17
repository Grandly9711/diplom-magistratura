#!/usr/bin/env python3
"""Probe runner error classification without Docker or executing fake Go code.

Only subprocess RETURN VALUES are injected into Probe.verify. A harness panic or
file error must be SetupFailure, never a semantic mutant kill. Real decode/query
errors and a verified document remain controls. This is author self-review.
"""

import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import types
import hashlib
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "conformance/finalizationstore/postgresql/projection.py"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--frozen-before", action="store_true", help="replay the captured run2 runner, before the fix")
    args = p.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    source = SOURCE.read_bytes()
    if args.frozen_before:
        source = (Path(__file__).resolve().parent / "run2/sources/conformance/finalizationstore/postgresql/projection.py.snapshot").read_bytes()
    m = types.ModuleType("projection_review")
    m.__file__ = str(SOURCE)
    exec(compile(source, str(SOURCE), "exec"), m.__dict__)
    result = {"author_self_review": True, "cases": [], "runner_sha256": hashlib.sha256(source).hexdigest(), "frozen_before": args.frozen_before}
    cases = [("panic", 2, "", "panic: injected checker panic\n", False, "SetupFailure"),
             ("file_error", 1, "", "open missing input: no such file\n", False, "SetupFailure"),
             ("decode_error", 1, "", "decode: finalizationcodec: invalid read document\n", False, "OracleFailure"),
             ("query_error", 1, "", "query: application: attempt snapshot mismatch\n", True, "accepted"),
             ("verified", 0, "verified pending\n", "", False, "accepted")]
    with tempfile.TemporaryDirectory(prefix="aprime-projection-review-") as temp:
        c = m.Probe.__new__(m.Probe)
        c.out, c.binary, c.verifications = Path(temp), Path(temp) / "not-executed", []
        for name, code, stdout, stderr, refusal, expected in cases:
            with patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], code, stdout, stderr)):
                try:
                    c.verify("pending", "{}", expect_rejection=refusal)
                except m.base.SetupFailure:
                    actual = "SetupFailure"
                except m.base.OracleFailure:
                    actual = "OracleFailure"
                else:
                    actual = "accepted"
            result["cases"].append({"name": name, "injected_exit_code": code, "expected": expected, "actual": actual, "passed": actual == expected})
    result["accepted"] = all(c["passed"] for c in result["cases"])
    (out / "review.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))
    raise SystemExit(0 if result["accepted"] else 1)


if __name__ == "__main__":
    main()
