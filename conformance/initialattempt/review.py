#!/usr/bin/env python3
"""Author check of SQL/checker failure classification, without DB or fake Go.

Injects returned SQL outcomes and subprocess completion values into actual
Case.accept/read. Authentication and codec correctness are not tested here.
--frozen-before reproduces the captured runner's wrong checker-ABI category.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import types
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("run.py")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--frozen-before", action="store_true")
    args = p.parse_args(); out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    archive = runpy.run_path(str(ROOT / "scripts/archived-evidence.py"))
    packet = "INITIAL-ATTEMPT-implementation-2026-10-17-evidence"
    source = (archive["read_file"](packet, "run5/sources/conformance/initialattempt/run.py.snapshot")
              if args.frozen_before else SOURCE.read_bytes())
    m = types.ModuleType("initial_runner_review"); m.__file__ = str(SOURCE)
    exec(compile(source, str(SOURCE), "exec"), m.__dict__)
    results = []
    def observe(name, fn, expected):
        try:
            fn()
        except m.base.SetupFailure:
            actual = "SetupFailure"
        except m.base.OracleFailure:
            actual = "OracleFailure"
        else:
            actual = "accepted"
        results.append({"name": name, "expected": expected, "actual": actual, "passed": actual == expected})
    for name, state, expected in [("sql_ok", "00000", "accepted"), ("cas_refusal", "PWC03", "OracleFailure"),
                                  ("context_refusal", "PIA02", "OracleFailure"), ("permission", "42501", "SetupFailure"),
                                  ("schema", "42P01", "SetupFailure"), ("lock_timeout", "55P03", "SetupFailure"),
                                  ("disconnect", None, "SetupFailure")]:
        def call(statement):
            if state is None:
                raise m.base.SetupFailure("psql disconnected")
            return state, []
        c = m.Case.__new__(m.Case)
        c.client = lambda role: types.SimpleNamespace(call=call, error="injected")
        c.command = lambda *args: "not executed"
        observe(name, lambda: c.accept(), expected)
    descriptor = json.loads(archive["read_file"](packet, "run5/fixtures/descriptors.json"))[0]
    cases = [("checker_ok", 0, "verified create\n", "", "accepted"),
             ("checker_wrong_confirmation", 0, "silent success\n", "", "SetupFailure"),
             ("checker_panic", 2, "", "panic: injected failure\n", "SetupFailure"),
             ("checker_file_error", 1, "", "open missing input: no such file\n", "SetupFailure"),
             ("checker_decode_error", 1, "", "decode: invalid document\n", "OracleFailure")]
    with tempfile.TemporaryDirectory(prefix="aprime-initial-oracle-") as temp:
        for name, code, stdout, stderr, expected in cases:
            c = m.Case.__new__(m.Case)
            c.out, c.binary, c.desc, c.verifications = Path(temp), Path(temp) / "never-executed", {"create": descriptor}, []
            c.connect = lambda role: types.SimpleNamespace(ok=lambda sql: [], value=lambda sql: "{}")
            with patch.object(m.subprocess, "run", return_value=subprocess.CompletedProcess([], code, stdout, stderr)):
                observe(name, lambda: c.read(), expected)
    report = {"author_self_review": True, "frozen_before": args.frozen_before, "source_sha256": hashlib.sha256(source).hexdigest(), "cases": results, "accepted": all(r["passed"] for r in results)}
    (out / "review.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
