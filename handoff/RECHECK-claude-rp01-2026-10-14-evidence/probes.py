"""Claude's independent recheck probes of the Codex RP-01 fix (14.10.2026).

Read-only with respect to the reviewed sources: every variant is a Go -overlay
built from the current files; copies end in .txt so the repository gate does
not build them. Run from the repository root:

    python3 -I -B handoff/RECHECK-claude-rp01-2026-10-14-evidence/probes.py --output DIR

DIR must not exist. The script records SHA-256 of the reviewed sources before
and after, every command with its exit code, and writes result.json. Each
variant runs the whole conformance/attemptstore package (Run, RunCommitRecovery,
RunQueryRecovery) under -race.

v0   current sources. Expected exit 0.
r1   my original p1 on the new suite: model LoadAttempt returns the projection
     without effect.Replay. Expected exit 1, truncated-journal load diagnostic.
r2   my original p2: model CommitAttempt decides on the projection without
     Replay. Expected exit 1, truncated-journal commit diagnostic.
g1   load and commit check only the journal head version against the
     projection's committed version, then use the projection. No Replay.
     Expected exit 0 = not detected by the new suite.
g2   load and commit call Replay only as a validator and discard its value,
     keeping the projection. Expected exit 0 = not detected.
g2l  g2 in LoadAttempt only. Expected exit 0 = not detected.
g2c  g2 in CommitAttempt only. Expected exit 0 = not detected.
s0   proposed case review-substituted-journal-at-use on the current model:
     a valid journal of equal length and committed version records a
     dispatched/uncertain attempt behind a retryable projection. Load must
     either fail with a zero snapshot or return the journal's Effect; commit
     must refuse without writes; restoring the journal restores commit.
     Expected exit 0.
s1   s0 on g1, s2 on g2, s2l on g2l: expected exit 1, load diagnostic.
s2c  s0 on g2c: expected exit 1, "admitted work through substituted journal".
"""

import argparse
import hashlib
import json
import os
import subprocess
import time

SUITE = "conformance/attemptstore/suite.go"
MODEL = "conformance/attemptstore/suite_test.go"
SOURCES = [
    SUITE, MODEL,
    "conformance/attemptstore/doc.go",
    "conformance/attemptstore/README.md",
    "conformance/attemptstore/seed.go",
    "conformance/attemptstore/commit_recovery.go",
    "conformance/attemptstore/commit_recovery_test.go",
    "conformance/attemptstore/query_recovery.go",
    "conformance/attemptstore/query_recovery_test.go",
    "internal/aprime/application/ports.go",
    "internal/aprime/effect/replay.go",
    "internal/aprime/effect/aggregate.go",
    "internal/aprime/attempt/state.go",
]


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def patch(text, old, new, name):
    if text.count(old) != 1:
        raise SystemExit(f"anchor for {name} not unique: {text.count(old)}")
    return text.replace(old, new)


LOAD = (
    "\treplayed, err := effect.Replay(record.Key.Identity, s.journal[slot(key)], record.Effect.Version())\n"
    "\tif err != nil {\n\t\treturn app.AttemptSnapshot{}, err\n\t}\n\trecord.Effect = replayed\n")
COMMIT = (
    "\treplayed, err := effect.Replay(record.Key.Identity, s.journal[index], record.Effect.Version())\n"
    "\tif err != nil {\n\t\treturn err\n\t}\n\trecord.Effect = replayed\n")


def head_check(journal, fail):
    return (f"\tif entries := {journal}; func() int64 {{\n"
            "\t\tif len(entries) == 0 {\n\t\t\treturn 0\n\t\t}\n"
            "\t\treturn entries[len(entries)-1].EffectVersion\n"
            f"\t}}() != record.Effect.Version() {{\n\t\t{fail}\n\t}}\n")


G1_LOAD = head_check("s.journal[slot(key)]", "return app.AttemptSnapshot{}, effect.ErrJournal")
G1_COMMIT = head_check("s.journal[index]", "return effect.ErrJournal")
G2_LOAD = LOAD.replace("replayed, err :=", "_, err :=").replace("\trecord.Effect = replayed\n", "")
G2_COMMIT = COMMIT.replace("replayed, err :=", "_, err :=").replace("\trecord.Effect = replayed\n", "")

MODELS = {
    "r1": [(LOAD, "")],
    "r2": [(COMMIT, "")],
    "g1": [(LOAD, G1_LOAD), (COMMIT, G1_COMMIT)],
    "g2": [(LOAD, G2_LOAD), (COMMIT, G2_COMMIT)],
    "g2l": [(LOAD, G2_LOAD)],
    "g2c": [(COMMIT, G2_COMMIT)],
}

CASE_ANCHOR = '\tt.Run("placement-at-commit", func(t *testing.T) {\n'
CASE = '''\tt.Run("review-substituted-journal-at-use", func(t *testing.T) {
\t\tfor _, prior := range []struct {
\t\t\tname             string
\t\t\tevents, recorded []attempt.Event
\t\t}{
\t\t\t{"cancelled-vs-dispatched", []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch},
\t\t\t\t[]attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted}},
\t\t\t{"no-effect-vs-uncertain", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven},
\t\t\t\t[]attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain}},
\t\t} {
\t\t\tt.Run(prior.name, func(t *testing.T) {
\t\t\t\t// The projection permits retry. A valid journal with the same length
\t\t\t\t// and committed version records an unresolved dispatched attempt.
\t\t\t\ts := withHistory(t, seed(t, 1), prior.events...)
\t\t\t\trecorded := withHistory(t, seed(t, 1), prior.recorded...)
\t\t\t\tif len(recorded.journal) != len(s.journal) || recorded.Effect.Version() != s.Effect.Version() {
\t\t\t\t\tt.Fatal("REVIEW: substitution must keep journal length and committed version")
\t\t\t\t}
\t\t\t\tneighbor := seed(t, 2)
\t\t\t\tf, ctx := open(t, factory, s, neighbor)
\t\t\t\tcorrupt := s
\t\t\t\tcorrupt.journal = recorded.journal
\t\t\t\tmustSetup(t, f.SetJournal(ctx, s.Key, corrupt.journal))
\t\t\t\tcheckRecoveryRecords(t, ctx, f, corrupt, neighbor)
\t\t\t\tfromJournal := s.AttemptSnapshot
\t\t\t\tfromJournal.Effect = recorded.Effect
\t\t\t\tloaded, err := f.Store.LoadAttempt(ctx, s.Key)
\t\t\t\tif err == nil && !reflect.DeepEqual(fromJournal, loaded) || err != nil && !reflect.DeepEqual(app.AttemptSnapshot{}, loaded) {
\t\t\t\t\tt.Fatalf("REVIEW: load returned projection facts absent from the valid journal: %v", err)
\t\t\t\t}
\t\t\t\tcheckRecoveryRecords(t, ctx, f, corrupt, neighbor)
\t\t\t\trejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), nil, "substituted journal")
\t\t\t\tcheckRecoveryRecords(t, ctx, f, corrupt, neighbor)
\t\t\t\tmustSetup(t, f.SetJournal(ctx, s.Key, s.journal))
\t\t\t\tcommitAndCheck(t, ctx, f, s, "new-attempt")
\t\t\t\tcheckRecoveryRecords(t, ctx, f, neighbor)
\t\t\t})
\t\t}
\t})
''' + CASE_ANCHOR

LOAD_TRUNC = "load admitted a projection with truncated journal or exposed a result"
COMMIT_TRUNC = "store admitted work through truncated journal gate"
LOAD_SUB = "REVIEW: load returned projection facts absent from the valid journal"
COMMIT_SUB = "store admitted work through substituted journal gate"

# name -> (model mutant or None, add proposed case, expected exit, diagnostic)
VARIANTS = [
    ("v0", None, False, 0, None),
    ("r1", "r1", False, 1, LOAD_TRUNC),
    ("r2", "r2", False, 1, COMMIT_TRUNC),
    ("g1", "g1", False, 0, None),
    ("g2", "g2", False, 0, None),
    ("g2l", "g2l", False, 0, None),
    ("g2c", "g2c", False, 0, None),
    ("s0", None, True, 0, None),
    ("s1", "g1", True, 1, LOAD_SUB),
    ("s2", "g2", True, 1, LOAD_SUB),
    ("s2l", "g2l", True, 1, LOAD_SUB),
    ("s2c", "g2c", True, 1, COMMIT_SUB),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.output)
    os.makedirs(out)
    root = os.getcwd()
    before = {path: sha(path) for path in SOURCES}
    suite = open(SUITE).read()
    model = open(MODEL).read()
    env = dict(os.environ)
    env["PATH"] = env.get("PATH", "") + ":/usr/local/go/bin"
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    report = {"go": subprocess.run(["go", "version"], capture_output=True, text=True, env=env).stdout.strip(),
              "sources_before": before, "variants": []}
    for name, mutant, add_case, want_exit, diagnostic in VARIANTS:
        folder = os.path.join(out, name)
        os.makedirs(folder)
        replace = {}
        if mutant:
            text = model
            for old, new in MODELS[mutant]:
                text = patch(text, old, new, mutant)
            path = os.path.join(folder, "suite_test.go.txt")
            open(path, "w").write(text)
            replace[os.path.join(root, MODEL)] = path
        if add_case:
            path = os.path.join(folder, "suite.go.txt")
            open(path, "w").write(patch(suite, CASE_ANCHOR, CASE, "case"))
            replace[os.path.join(root, SUITE)] = path
        command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v"]
        if replace:
            overlay = os.path.join(folder, "overlay.json")
            json.dump({"Replace": replace}, open(overlay, "w"), indent=2)
            command.append("-overlay=" + overlay)
        command.append("./conformance/attemptstore")
        started = time.monotonic()
        run = subprocess.run(command, capture_output=True, text=True, env=env)
        text = run.stdout + run.stderr
        open(os.path.join(folder, "go-test.txt"), "w").write(text)
        ok = (run.returncode == want_exit and "[build failed]" not in text
              and "WARNING: DATA RACE" not in text and (diagnostic is None or diagnostic in text))
        if add_case and want_exit == 0:
            ok = ok and "--- PASS: TestReferenceModelSatisfiesAttemptStoreContract/review-substituted-journal-at-use " in text
        report["variants"].append({"name": name, "command": command, "exit": run.returncode,
                                   "expected_exit": want_exit, "diagnostic": diagnostic,
                                   "seconds": round(time.monotonic() - started, 1), "as_expected": ok,
                                   "failed_tests": [line.strip() for line in text.splitlines() if line.strip().startswith("--- FAIL")]})
        print(name, run.returncode, "ok" if ok else "UNEXPECTED", flush=True)
    after = {path: sha(path) for path in SOURCES}
    report["sources_after"] = after
    report["accepted"] = before == after and all(v["as_expected"] for v in report["variants"])
    json.dump(report, open(os.path.join(out, "result.json"), "w"), indent=2)
    print("accepted:", report["accepted"])


if __name__ == "__main__":
    main()
