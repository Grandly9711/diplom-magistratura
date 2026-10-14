#!/usr/bin/env python3
"""Check exact event replay and journal oracles through Go overlays only."""

import argparse
import datetime
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time


REPLAY = "internal/aprime/effect/replay.go"
MODEL = "conformance/attemptstore/suite_test.go"
CORE = "TestReplayRejectsMalformedJournal"
STORE = "TestReferenceModelSatisfiesAttemptStoreContract"
VERSIONS = "entry.EffectVersion != next.Version() || entry.AttemptVersion != latest.Version"
FINAL = '\tif current.Version() != expectedVersion {\n\t\treturn Effect{}, fmt.Errorf("%w: committed version mismatch", ErrJournal)\n\t}\n'
BEGIN = '\t\t\tif entry.Input != (Input{}) {\n\t\t\t\treturn Effect{}, fmt.Errorf("%w: entry %d: begin contains input", ErrJournal, index)\n\t\t\t}\n'
APPEND = '\ts.journal[index] = append(s.journal[index], effect.JournalEntry{\n\t\tKind: effect.BeginAttemptEntry, AttemptID: c.AttemptID, EffectVersion: next.Version()})'
REWRITE = '\n\t\tif len(s.journal[slot(record.Key)]) >= 8 && s.journal[slot(record.Key)][4].Input.Event == "observe_or_wait" {\n\t\t\ts.journal[slot(record.Key)][4].Input.Event = "reconciliation_started"\n\t\t\ts.journal[slot(record.Key)][5].Input.Event = "still_unknown"\n\t\t}'
DIAGNOSTIC = "replay admitted malformed journal or lost error identity"
JOURNAL = "store lost exact journal inputs, order or versions"

# Each variant must fail at its specific semantic oracle; build failures and
# unrelated failures do not count. The valid alternative journal has the same
# Effect projection, so a snapshot-only oracle would miss its substitution.
MUTANTS = [
    ("ignore-effect-version", REPLAY, [(VERSIONS, "entry.AttemptVersion != latest.Version")], CORE + "/effect-version-gap", DIAGNOSTIC),
    ("ignore-attempt-version", REPLAY, [(VERSIONS, "entry.EffectVersion != next.Version() || latest.ID == \"\"")], CORE + "/attempt-version-gap", DIAGNOSTIC),
    ("ignore-committed-version", REPLAY, [(FINAL, "")], CORE + "/truncated-tail", DIAGNOSTIC),
    ("ignore-begin-input", REPLAY, [(BEGIN, "")], CORE + "/begin-with-input", DIAGNOSTIC),
    ("expose-failed-prefix", REPLAY,
     [('return Effect{}, fmt.Errorf("%w: entry %d: %w", ErrJournal, index, err)',
       'return current, fmt.Errorf("%w: entry %d: %w", ErrJournal, index, err)')],
     CORE + "/foreign-basis", "failed replay exposed usable prefix"),
    ("normalize-foreign-basis", REPLAY,
     [('next, err = current.Advance(entry.AttemptID, entry.Input)',
       'if entry.Input.Basis.Kind != "" { entry.Input.Basis.Binding = Binding{Identity: identity, AttemptID: entry.AttemptID} }; next, err = current.Advance(entry.AttemptID, entry.Input)')],
     CORE + "/foreign-basis", DIAGNOSTIC),
    ("normalize-foreign-attempt", REPLAY,
     [('next, err = current.Advance(entry.AttemptID, entry.Input)',
       'next, err = current.Advance(current.attempts[len(current.attempts)-1].ID, entry.Input)')],
     CORE + "/foreign-attempt", DIAGNOSTIC),
    ("invent-equivalent-seed-history", MODEL,
     [('s.journal[slot(record.Key)] = append([]effect.JournalEntry(nil), seed.Journal...)',
       's.journal[slot(record.Key)] = append([]effect.JournalEntry(nil), seed.Journal...)' + REWRITE)],
     STORE + "/exact-event-seeds/waited-twice", JOURNAL),
    ("commit-without-journal-entry", MODEL, [(APPEND, "")], STORE + "/commit-preserves-records", JOURNAL),
    ("commit-wrong-journal-version", MODEL, [(APPEND, APPEND.replace("next.Version()", "next.Version()-1"))],
     STORE + "/commit-preserves-records", JOURNAL),
    ("rewrite-prior-basis-free-events", MODEL,
     [(APPEND, APPEND + REWRITE.replace("slot(record.Key)", "index").replace("\n\t\t", "\n\t"))],
     STORE + "/exact-event-seeds/waited-twice", JOURNAL),
    ("inspection-aliases-journal", MODEL,
     [('return append([]effect.JournalEntry(nil), entries...), nil', 'return entries, nil')],
     STORE + "/journal-inspection-is-detached", JOURNAL),
    ("placement-hook-masks-gate-with-expired-lease", MODEL,
     [('record.Placement = placement', 'record.Placement = placement\n\t\t\ts.expired[slot(key)] = true')],
     STORE + "/placement-at-commit/cluster", "valid commit refused"),
]


def hashes(root):
    paths = sorted((root / "internal/aprime").rglob("*.go")) + sorted((root / "conformance/attemptstore").glob("*.go"))
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def run(root, out, name, command):
    wall, mono = time.time(), time.monotonic()
    result = subprocess.run(command, cwd=root, env=dict(os.environ, GOCACHE="/tmp/diplom-go-cache"),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180)
    elapsed, wall_elapsed = time.monotonic() - mono, time.time() - wall
    (out / (name + ".txt")).write_text(result.stdout)
    return {"command": command, "exit_code": result.returncode,
            "started_at": datetime.datetime.fromtimestamp(wall, datetime.timezone.utc).isoformat(),
            "monotonic_seconds": elapsed, "wall_seconds": wall_elapsed,
            "host_suspended": abs(wall_elapsed - elapsed) > 60}, result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    root, out = Path.cwd(), Path(args.output).resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = hashes(root)
    report = {"go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "sources_before": before, "mutants": [], "accepted": False}
    try:
        baseline, output = run(root, out, "baseline-race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
            "./internal/aprime/...", "./conformance/attemptstore"])
        report["baseline"] = baseline
        if baseline["exit_code"] != 0 or baseline["host_suspended"] or "--- PASS: " + STORE + " " not in output:
            raise RuntimeError("baseline is not green uninterrupted evidence")
        for name, source, edits, test, diagnostic in MUTANTS:
            original = (root / source).read_text()
            mutated = original
            for needle, replacement in edits:
                if mutated.count(needle) != 1:
                    raise RuntimeError("mutation anchor is not unique: " + name)
                mutated = mutated.replace(needle, replacement, 1)
            (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), mutated.splitlines(True), fromfile=source, tofile=source + " (overlay)")))
            with tempfile.TemporaryDirectory(prefix="aprime-event-replay-") as temporary:
                folder = Path(temporary)
                altered, overlay = folder / Path(source).name, folder / "overlay.json"
                altered.write_text(mutated)
                overlay.write_text(json.dumps({"Replace": {str(root / source): str(altered)}}))
                pattern = "/".join("^" + re.escape(part) + "$" for part in test.split("/"))
                package = "./internal/aprime/effect" if source == REPLAY else "./conformance/attemptstore"
                record, output = run(root, out, name, ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v",
                    "-overlay=" + str(overlay), "-run=" + pattern, package])
                record.update(name=name, source=source, named_test=test, diagnostic=diagnostic,
                              killed=record["exit_code"] == 1 and not record["host_suspended"]
                              and "[build failed]" not in output and "WARNING: DATA RACE" not in output
                              and "--- FAIL: " + test + " " in output and diagnostic in output)
                report["mutants"].append(record)
                if not record["killed"]:
                    raise RuntimeError("mutant did not fail for its named semantic reason: " + name)
                print(name + ": expected semantic failure", flush=True)
        if hashes(root) != before:
            raise RuntimeError("sources changed during overlays")
        report["accepted"] = True
    finally:
        report["sources_after"] = hashes(root)
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        (out / "sources.sha256").write_text("".join(f"{digest}  {path}\n" for path, digest in before.items()))
    print(f"{len(report['mutants'])} broken replay/journal variants rejected; sources unchanged", flush=True)


if __name__ == "__main__":
    main()
