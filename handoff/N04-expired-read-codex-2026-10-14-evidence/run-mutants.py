#!/usr/bin/env python3
"""Check N-4 historical reads after claim expiry without renewing write authority.

Run from the repository root with a new --output directory. The baseline runs
pure A-prime and all AttemptStore reference suites under -race. Overlays then
deny expired reads, secretly renew/write on reads, retain stale keys or expiry,
cache a replaced reader and bypass the proposal's conditional commit result.
Every kill requires its exact named semantic FAIL; source changes, races,
build failures and interrupted host timing reject the evidence. No real clock,
database role or external service is exercised; Go sources are never rewritten.
"""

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
PEER_PATH = ROOT / "handoff/RECHECK-claude-application-store-2026-10-14-evidence/query_probes.py"
BASE, PEER = runpy.run_path(str(BASE_PATH)), runpy.run_path(str(PEER_PATH))
MODEL, CLIENT, SERVICE = PEER["MODEL"], PEER["CLIENT"], "internal/aprime/application/attempts.go"
STORE = "TestReferenceModelSatisfiesAttemptStoreContract/expired-claim-read"
QUERY = "TestReferenceModelSatisfiesQueryRecoveryContract/expired-claim"
CASES = ["unknown", "closed-unknown", "cancelled-child", "no-effect-child"]
READ_END = "\treturn record, nil\n}\n\nfunc (s *modelStore) CommitAttempt"
RENEW = "\tif s.expired[slot(key)] {\n\t\ts.expired[slot(key)] = false\n\t}\n" + READ_END
WRITE = ("\tif s.expired[slot(key)] {\n\t\twritten := record\n\t\twritten.Operation.Version++\n"
         "\t\ts.records[slot(key)] = written\n\t}\n" + READ_END)
KEY_CHECK = "\tif record.Key != key {\n\t\treturn app.AttemptSnapshot{}, app.ErrSnapshot\n\t}\n"
COMMIT_ERROR = ('if err := s.store.CommitAttempt(ctx, commit); err != nil {\n'
                '\t\treturn effect.Effect{}, fmt.Errorf("commit attempt: %w", err)\n\t}')
# name, path -> exact edits, named test, expected semantic diagnostic
MUTANTS = [
    ("load-denies-expired-current-key", {MODEL: [PEER["EXPIRED_READ"]]}, STORE,
     "expired current claim lost inspectable records"),
] + [
    ("query-denies-expired-" + case, {MODEL: [PEER["EXPIRED_READ"]]}, QUERY + "/" + case,
     "query refused inspectable records") for case in CASES
] + [
    ("load-renews-claim", {MODEL: [(READ_END, RENEW)]}, STORE,
     "store admitted work through expired claim after read gate"),
    ("query-renews-claim", {MODEL: [(READ_END, RENEW)]}, QUERY + "/no-effect-child",
     "store admitted work through expired claim after query gate"),
    ("load-writes-during-expiry-inspection", {MODEL: [(READ_END, WRITE)]}, STORE,
     "commit recovery changed stored outcome/history/context"),
    ("replacement-retains-expiry", {MODEL: [("\t\t\ts.expired[slot(key)] = false\n", "")]}, STORE,
     "valid commit refused: application: attempt commit conflict"),
    ("expiry-hook-does-nothing", {MODEL: [("s.expired[slot(key)] = true", "s.expired[slot(key)] = false")]}, STORE,
     "store admitted work through expired claim after read gate"),
    ("load-ignores-replaced-key", {MODEL: [(KEY_CHECK, "")]}, STORE,
     "replacement admitted an expired reader's stale key or exposed a result"),
    ("failed-stale-read-exposes-snapshot", {MODEL: [(KEY_CHECK, KEY_CHECK.replace("return app.AttemptSnapshot{},", "return record,"))]}, STORE,
     "replacement admitted an expired reader's stale key or exposed a result"),
    ("query-caches-expired-reader", {CLIENT: [PEER["CACHE_FIELD"], PEER["CACHE_READ"]]}, QUERY + "/unknown",
     "expired reader retained a replaced claim key"),
    ("service-exposes-expired-proposal", {SERVICE: [(COMMIT_ERROR, COMMIT_ERROR.replace("return effect.Effect{},", "return next,"))]}, STORE,
     "unconfirmed proposal exposed a usable result"),
]


def hashes():
    """Pin all tested Go inputs, this runner and imported mutation helpers."""
    result = BASE["hashes"](ROOT)
    for path in (Path(__file__), BASE_PATH, PEER_PATH):
        result[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def variant(out, name, edits, test):
    """Compile exact source substitutions in temporary overlays only."""
    with tempfile.TemporaryDirectory(prefix="aprime-n04-") as temporary:
        folder, replacements = Path(temporary), {}
        for path, changes in edits.items():
            original = (ROOT / path).read_text()
            mutated = original
            for old, new in changes:
                if mutated.count(old) != 1:
                    raise RuntimeError("mutation anchor is not unique: " + name + ": " + path)
                mutated = mutated.replace(old, new, 1)
            source = folder / Path(path).name
            source.write_text(mutated)
            replacements[str(ROOT / path)] = str(source)
            (out / (name + "-" + Path(path).name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=path, tofile=path + " (overlay)")))
        overlay = folder / "overlay.json"
        overlay.write_text(json.dumps({"Replace": replacements}))
        pattern = "/".join("^" + re.escape(part) + "$" for part in test.split("/"))
        return BASE["run"](ROOT, out, name, ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                            "-overlay=" + str(overlay), "-run=" + pattern, "./conformance/attemptstore"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = hashes()
    report = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
              "go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "sources_before": before, "mutants": [], "accepted": False}
    try:
        record, output = BASE["run"](ROOT, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race",
                                     "-count=1", "-v", "./internal/aprime/...", "./conformance/attemptstore"])
        report["baseline"] = record
        tests = [STORE] + [QUERY + "/" + case for case in CASES]
        if (record["exit_code"] != 0 or record["host_suspended"] or "WARNING: DATA RACE" in output
                or not all("--- PASS: " + test + " " in output for test in tests)):
            raise RuntimeError("baseline did not pass all N-4 outcomes")
        for name, edits, test, diagnostic in MUTANTS:
            record, output = variant(out, name, edits, test)
            failed = [line.strip().split()[2] for line in output.splitlines() if line.strip().startswith("--- FAIL: ")]
            allowed = {"/".join(test.split("/")[:i]) for i in range(1, len(test.split("/")) + 1)}
            killed = (record["exit_code"] == 1 and not record["host_suspended"] and "[build failed]" not in output
                      and "[setup failed]" not in output and "WARNING: DATA RACE" not in output
                      and test in failed and not (set(failed) - allowed) and diagnostic in output)
            record.update(name=name, named_test=test, diagnostic=diagnostic, failed_tests=failed, killed=killed)
            report["mutants"].append(record)
            if not killed:
                raise RuntimeError("named semantic failure missing: " + name)
            print(name + ": expected semantic failure", flush=True)
        if hashes() != before:
            raise RuntimeError("tested inputs changed during overlays")
        report["accepted"] = True
    finally:
        report["sources_after"] = hashes()
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print(f"{len(MUTANTS)} N-4 violations detected; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
