#!/usr/bin/env python3
"""Author check of the reused SQL oracle's failure classification, without DB.

Injects returned SQLSTATE/message pairs into the actual Session.expect method.
It verifies that only the named semantic acceptance raises OracleFailure;
wrong profile, permission, schema, timeout and transport failures are setup.
This is not another PostgreSQL execution or independent review.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import types

SOURCE = Path(__file__).with_name("run.py")
spec = importlib.util.spec_from_file_location("write_context_review", SOURCE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    out = p.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    cases = [("intended_rejection", "PWC03", "write context eligibility rejected", "accepted"),
             ("semantic_acceptance", "00000", "", "OracleFailure"),
             ("wrong_profile", "PWC01", "write context requires another profile", "SetupFailure"),
             ("wrong_message", "PWC03", "unrelated error", "SetupFailure"),
             ("permissions", "42501", "permission denied", "SetupFailure"),
             ("schema", "42P01", "relation does not exist", "SetupFailure"),
             ("statement_timeout", "57014", "canceling statement due to statement timeout", "SetupFailure"),
             ("disconnect", None, "", "SetupFailure")]
    for name, state, message, expected in cases:
        def call(statement):
            if state is None:
                raise m.base.SetupFailure("psql disconnected before reporting SQLSTATE")
            return state, ["{}"] if state == "00000" else []
        fake = types.SimpleNamespace(call=call, error=message)
        try:
            m.base.Session.expect(fake, "not executed", "PWC03", "write context eligibility rejected", "lease gate ignored")
        except m.base.SetupFailure:
            actual = "SetupFailure"
        except m.base.OracleFailure:
            actual = "OracleFailure"
        else:
            actual = "accepted"
        rows.append({"name": name, "injected_sqlstate": state, "expected": expected, "actual": actual, "passed": actual == expected})
    report = {"author_self_review": True, "runner_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              "accepted": all(r["passed"] for r in rows), "cases": rows}
    (out / "review.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
