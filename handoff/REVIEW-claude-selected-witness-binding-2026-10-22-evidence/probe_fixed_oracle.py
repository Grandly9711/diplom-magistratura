#!/usr/bin/env python3
"""Check 005 installation refusals and the seven existing recovery scenarios.

The operator supplies a repository snapshot and a fresh output directory. Only
the owned, networkless disposable PostgreSQL stand is used. Failed installation
must preserve the old function/grants and Attempt; setup errors reject this run.
This supplements selected_binding.py without changing any historical runner.
"""
import importlib.util
import json
from pathlib import Path
import sys
import time


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    root, out = (Path(value).resolve() for value in sys.argv[1:])
    selected = load("selected_binding_probe", root / "conformance/operationstore/postgresql/selected_binding.py")
    recovery = load("selected_recovery_probe", root / "conformance/operationstore/postgresql/finalize_recovery.py")
    # Reuse the same fixture/oracle classes; no historical source is edited.
    recovery.m = selected.finalize
    base, finalize = selected.base, selected.finalize
    out.mkdir(parents=True, exist_ok=False)
    stand = finalize.Stand(out)
    extra = {
             "conformance/operationstore/postgresql/finalize_recovery.py": base.digest(root / "conformance/operationstore/postgresql/finalize_recovery.py")}
    before = {**selected.sources(), **extra}
    report = {"accepted": False, "image": base.IMAGE, "sources_before": before, "cases": []}
    source = selected.MIGRATION.read_text()
    previous = finalize.MIGRATION.read_text() + "\n" + selected.binding.MIGRATION.read_text()
    wall, mono = time.time(), time.monotonic()

    def installation(c, existing):
        """A failed operator migration leaves the pre-installation data/API intact."""
        attempt = c.attempt() if existing else None
        snapshot = finalize.snapshot(c, attempt) if attempt else None
        expected = selected.receipt(stand, c.database, finalize.MIGRATION.read_text())
        diagnostic = "requires empty attempts" if existing else "requires 004"
        # Claude review copy: the last statement of the full script is COMMIT of an
        # aborted transaction (00000), so check the full transcript and the guard prefix.
        state, lines = c.admin.call(source)
        base.require(any("23514" in l and diagnostic in l for l in lines), "unsupported installation accepted (full script)")
        base.require(not any(l.startswith("COMMIT") for l in lines), "aborted install reported COMMIT")
        c.admin.ok("ROLLBACK;")
        prefix = source[:source.index("$$;\n") + 4]
        c.admin.expect(prefix, "23514", diagnostic, "unsupported installation accepted")
        c.admin.ok("ROLLBACK;")
        base.require(selected.receipt(stand, c.database, finalize.MIGRATION.read_text()) == expected,
                     "rejected installation changed API/grants")
        if attempt:
            base.require(finalize.snapshot(c, attempt) == snapshot, "rejected installation changed Attempt")

    try:
        stand.up()
        report["postgres_version"] = stand.version
        stand.database("tpl_no_binding", finalize.MIGRATION.read_text())
        stand.database("tpl_previous", previous)
        stand.database("tpl_current", previous + "\n" + source)
        cases = [("missing_004", "tpl_no_binding", lambda c: installation(c, False)),
                 ("existing_attempt", "tpl_previous", lambda c: installation(c, True))]
        cases += [("recovery_" + name, "tpl_current", fn) for name, fn, _ in recovery.EXTRA_CASES]
        for name, template, fn in cases:
            record = base.run_case(stand, template, name, fn, out / name)
            report["cases"].append(record)
            base.require(record["accepted"], "005 supplemental case failed: " + name)
        report["accepted"] = True
    except Exception as error:
        report["error"] = type(error).__name__ + ": " + str(error)
    finally:
        try:
            report["cleanup"] = stand.down()
        except Exception as error:
            report["cleanup"] = False
            report["cleanup_error"] = str(error)
        report["sources_after"] = {**selected.sources(), **{path: base.digest(Path(path) if Path(path).is_absolute() else root / path) for path in extra}}
        report["sources_unchanged"] = before == report["sources_after"]
        report["seconds"] = time.monotonic() - mono
        report["host_suspended"] = abs(time.time() - wall - report["seconds"]) > 60
        report["accepted"] = report["accepted"] and report["cleanup"] and report["sources_unchanged"] and not report["host_suspended"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "commands.json").write_text(json.dumps(stand.commands, indent=2) + "\n")
    print(json.dumps({key: report.get(key) for key in ["accepted", "error", "cleanup", "sources_unchanged"]}))
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
