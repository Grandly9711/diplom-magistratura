#!/usr/bin/env python3
"""Check RP-01 load/commit gates and privileged journal fault controls."""

import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
BASE_PATH = ROOT / "handoff/AP02-event-replay-codex-2026-10-14-evidence/run-mutants.py"
BASE = runpy.run_path(str(BASE_PATH))
MODEL = "conformance/attemptstore/suite_test.go"
TOP = "TestReferenceModelSatisfiesAttemptStoreContract/truncated-journal-at-use"
LOAD = ('\treplayed, err := effect.Replay(record.Key.Identity, s.journal[slot(key)], record.Effect.Version())\n'
        '\tif err != nil {\n\t\treturn app.AttemptSnapshot{}, err\n\t}\n\trecord.Effect = replayed\n')
COMMIT = ('\treplayed, err := effect.Replay(record.Key.Identity, s.journal[index], record.Effect.Version())\n'
          '\tif err != nil {\n\t\treturn err\n\t}\n\trecord.Effect = replayed\n')
SET = '\t\t\ts.journal[slot(key)] = append([]effect.JournalEntry(nil), entries...)\n'
LOAD_DIAG = "load admitted a projection with truncated journal or exposed a result"
MUTANTS = []
for history in ["cancelled", "no-effect"]:
    MUTANTS.extend([
        ("load-projection-" + history, [(LOAD, "")], history, LOAD_DIAG),
        ("commit-projection-" + history, [(COMMIT, "")], history,
         "store admitted work through truncated journal gate"),
    ])
MUTANTS.extend([
    ("failed-load-exposes-projection", [(LOAD, LOAD.replace("return app.AttemptSnapshot{}, err", "return record, err"))],
     "cancelled", LOAD_DIAG),
    ("load-ignores-committed-counter", [(LOAD, LOAD.replace("record.Effect.Version()", "int64(len(s.journal[slot(key)]))"))],
     "cancelled", LOAD_DIAG),
    ("failed-load-writes", [(LOAD, LOAD.replace("return app.AttemptSnapshot{}, err",
      "record.Operation.Version++; s.records[slot(key)] = record; return app.AttemptSnapshot{}, err"))],
     "cancelled", "commit recovery changed stored outcome/history/context"),
    ("failed-commit-writes", [(COMMIT, COMMIT.replace("return err",
      "record.Operation.Version++; s.records[index] = record; return err"))],
     "cancelled", "rejected truncated journal commit changed persisted records"),
    ("journal-hook-does-nothing", [(SET, "")], "cancelled", "store lost exact journal inputs, order or versions"),
    ("journal-hook-masks-gate-with-expired-lease", [(SET, SET + '\t\t\ts.expired[slot(key)] = true\n')],
     "cancelled", "valid commit refused"),
])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = BASE["hashes"](ROOT)
    report = {"go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "base_runner_sha256": hashlib.sha256(BASE_PATH.read_bytes()).hexdigest(),
              "sources_before": before, "mutants": [], "accepted": False}
    try:
        baseline, text = BASE["run"](ROOT, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
            "./internal/aprime/...", "./conformance/attemptstore"])
        report["baseline"] = baseline
        if baseline["exit_code"] != 0 or baseline["host_suspended"] or "--- PASS: " + TOP + "/cancelled " not in text:
            raise RuntimeError("baseline is not green uninterrupted evidence")
        original = (ROOT / MODEL).read_text()
        for name, edits, case, diagnostic in MUTANTS:
            mutated = original
            for old, new in edits:
                if mutated.count(old) != 1:
                    raise RuntimeError("mutation anchor is not unique: " + name)
                mutated = mutated.replace(old, new, 1)
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=MODEL, tofile=MODEL + " (overlay)")))
            test = TOP + "/" + case
            with tempfile.TemporaryDirectory(prefix="aprime-rp01-") as temporary:
                folder = Path(temporary)
                source, overlay = folder / "suite_test.go", folder / "overlay.json"
                source.write_text(mutated)
                overlay.write_text(json.dumps({"Replace": {str(ROOT / MODEL): str(source)}}))
                pattern = "/".join("^" + re.escape(part) + "$" for part in test.split("/"))
                record, text = BASE["run"](ROOT, out, name, ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                    "-overlay=" + str(overlay), "-run=" + pattern, "./conformance/attemptstore"])
            record.update(name=name, named_test=test, diagnostic=diagnostic,
                          killed=record["exit_code"] == 1 and not record["host_suspended"]
                          and "[build failed]" not in text and "WARNING: DATA RACE" not in text
                          and "--- FAIL: " + test + " " in text and diagnostic in text)
            report["mutants"].append(record)
            if not record["killed"]:
                raise RuntimeError("mutant did not fail for its named semantic reason: " + name)
            print(name + ": expected semantic failure", flush=True)
        if BASE["hashes"](ROOT) != before:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report["sources_after"] = BASE["hashes"](ROOT)
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print(f"{len(report['mutants'])} RP-01 violations detected; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
