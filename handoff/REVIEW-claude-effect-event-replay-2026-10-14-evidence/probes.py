"""Claude's review probes of the Codex AP-02 slice (event seeds/replay, 14.10.2026).

Read-only with respect to the reviewed sources: every variant is a Go -overlay
built from the current files; copies end in .txt so the repository gate does
not build them. Run from the repository root:

    python3 -I -B handoff/REVIEW-claude-effect-event-replay-2026-10-14-evidence/probes.py --output DIR

DIR must not exist. The script records SHA-256 of the reviewed sources before
and after, every command with its exit code, and writes result.json.

v0  the three reference suites on the current model (expected exit 0).
p1  model LoadAttempt returns the stored projection without effect.Replay.
    ports.go now requires replay at load; expected exit 0 = not detected.
p2  model CommitAttempt decides on the stored projection without replay.
    Expected exit 0 = not detected.
c0  proposed case: a privileged SetJournal hook truncates the journal behind a
    consistent projection; LoadAttempt must fail with a zero snapshot and a
    commit must be refused without writes. Current model: expected exit 0.
c1  c0 on the p1 model: expected exit 1, "LoadAttempt accepted".
c2  c0 on the p2 model: expected exit 1, "admitted work through truncated journal".
f1  effect.Replay round trip: 1000 random live walks (BeginAttempt/Advance with
    every FSM event) replay to the live value; every single-entry deletion and
    adjacent swap fails with ErrJournal and a zero Effect. Expected exit 0.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

SUITE = "conformance/attemptstore/suite.go"
MODEL = "conformance/attemptstore/suite_test.go"
SOURCES = [
    SUITE, MODEL,
    "conformance/attemptstore/seed.go",
    "conformance/attemptstore/commit_recovery.go",
    "conformance/attemptstore/commit_recovery_test.go",
    "conformance/attemptstore/query_recovery.go",
    "conformance/attemptstore/query_recovery_test.go",
    "internal/aprime/application/ports.go",
    "internal/aprime/effect/replay.go",
    "internal/aprime/effect/replay_test.go",
    "internal/aprime/effect/aggregate.go",
]


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def patch(text, old, new, name):
    if text.count(old) != 1:
        raise SystemExit(f"anchor for {name} not unique: {text.count(old)}")
    return text.replace(old, new)


LOAD_REPLAY = (
    "\treplayed, err := effect.Replay(record.Key.Identity, s.journal[slot(key)], record.Effect.Version())\n"
    "\tif err != nil {\n\t\treturn app.AttemptSnapshot{}, err\n\t}\n\trecord.Effect = replayed\n")
COMMIT_REPLAY = (
    "\treplayed, err := effect.Replay(record.Key.Identity, s.journal[index], record.Effect.Version())\n"
    "\tif err != nil {\n\t\treturn err\n\t}\n\trecord.Effect = replayed\n")
FIELD = (
    "\tInspectJournal func(context.Context, app.AttemptKey) ([]effect.JournalEntry, error)\n",
    "\tInspectJournal func(context.Context, app.AttemptKey) ([]effect.JournalEntry, error)\n"
    "\tSetJournal     func(context.Context, app.AttemptKey, []effect.JournalEntry) error\n",
)
CASE = (
    '\tt.Run("commit-preserves-records", func(t *testing.T) {\n',
    '\tt.Run("review-truncated-journal-fails-closed", func(t *testing.T) {\n'
    "\t\ts := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.CancelBeforeDispatch)\n"
    "\t\tf, ctx := open(t, factory, s)\n"
    "\t\t// Lose the last Advance behind a consistent projection (no version change).\n"
    "\t\tmustSetup(t, f.SetJournal(ctx, s.Key, s.journal[:len(s.journal)-1]))\n"
    "\t\tif loaded, err := f.Store.LoadAttempt(ctx, s.Key); err == nil || !reflect.DeepEqual(loaded, app.AttemptSnapshot{}) {\n"
    '\t\t\tt.Fatalf("REVIEW: LoadAttempt accepted a projection whose journal is truncated: %v", err)\n'
    "\t\t}\n"
    '\t\trejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), nil, "truncated journal")\n'
    "\t})\n"
    '\tt.Run("commit-preserves-records", func(t *testing.T) {\n',
)
HOOK = (
    "\t\tInspect: func(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {\n",
    "\t\tSetJournal: func(ctx context.Context, key app.AttemptKey, entries []effect.JournalEntry) error {\n"
    "\t\t\ts.mu.Lock()\n\t\t\tdefer s.mu.Unlock()\n"
    "\t\t\tif _, ok := s.journal[slot(key)]; !ok {\n\t\t\t\treturn app.ErrSnapshot\n\t\t\t}\n"
    "\t\t\ts.journal[slot(key)] = append([]effect.JournalEntry(nil), entries...)\n"
    "\t\t\treturn nil\n\t\t},\n"
    "\t\tInspect: func(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {\n",
)

ROUND_TRIP = '''package effect_test

import (
	"errors"
	"fmt"
	"math/rand/v2"
	"reflect"
	"testing"

	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// Live BeginAttempt/Advance journals replay to the live value; a deleted or
// swapped entry fails closed with ErrJournal and a zero Effect.
func TestReviewReplayRoundTrip(t *testing.T) {
	events := []attempt.Event{attempt.GuardAllow, attempt.GuardDeny, attempt.GuardNoOp, attempt.CancelBeforeDispatch,
		attempt.DispatchCommitted, attempt.ResponseReceived, attempt.NoEffectProven, attempt.DispatchUncertain,
		attempt.EffectObserved, attempt.CurrentAbsenceObserved, attempt.EvidenceUnavailable, attempt.ReconciliationStarted,
		attempt.ObserveOrWait, attempt.StillUnknown, attempt.EscalateReconciliation}
	kinds := map[attempt.Event]effect.BasisKind{
		attempt.GuardAllow: effect.GuardDecisionRecord, attempt.GuardDeny: effect.GuardDecisionRecord,
		attempt.GuardNoOp: effect.GuardDecisionRecord, attempt.CancelBeforeDispatch: effect.CancellationRecord,
		attempt.DispatchCommitted: effect.AuthorizedCommandRecord, attempt.ResponseReceived: effect.ReceiptRecord,
		attempt.NoEffectProven: effect.NoEffectProofRecord, attempt.EffectObserved: effect.WitnessEffectRecord,
		attempt.CurrentAbsenceObserved: effect.WitnessAbsenceRecord, attempt.EscalateReconciliation: effect.EscalationRecord}
	id := effect.Identity{OperationID: "operation", EffectID: "effect", PlanID: "plan"}
	random := rand.New(rand.NewPCG(14, 10))
	applied, attempts, entriesTotal, mutated := map[attempt.Event]int{}, 0, 0, 0
	for walk := range 1000 {
		e, err := effect.New(id)
		if err != nil {
			t.Fatal(err)
		}
		var entries []effect.JournalEntry
		ref := 0
		for range 30 {
			ref++
			if len(e.Attempts()) == 0 || random.IntN(5) == 0 {
				attemptID := fmt.Sprintf("attempt-%d", ref)
				next, err := e.BeginAttempt(attemptID)
				if err != nil {
					continue
				}
				e, attempts = next, attempts+1
				entries = append(entries, effect.JournalEntry{Kind: effect.BeginAttemptEntry, AttemptID: attemptID, EffectVersion: e.Version()})
				continue
			}
			current := e.Attempts()[len(e.Attempts())-1]
			event := events[random.IntN(len(events))]
			input := effect.Input{Event: event}
			if kind := kinds[event]; kind != "" {
				input.Basis = effect.Basis{Kind: kind, Reference: fmt.Sprintf("ref-%d", ref),
					Binding: effect.Binding{Identity: id, AttemptID: current.ID}}
			}
			if event == attempt.GuardAllow {
				input.ReservationRef = fmt.Sprintf("reservation-%d", ref)
			}
			next, err := e.Advance(current.ID, input)
			if err != nil {
				continue
			}
			e = next
			applied[event]++
			latest := e.Attempts()[len(e.Attempts())-1]
			entries = append(entries, effect.JournalEntry{Kind: effect.AdvanceEntry, AttemptID: current.ID,
				EffectVersion: e.Version(), AttemptVersion: latest.Version, Input: input})
		}
		entriesTotal += len(entries)
		got, err := effect.Replay(id, entries, e.Version())
		if err != nil || !reflect.DeepEqual(e, got) {
			t.Fatalf("walk %d: a live journal did not replay to the live value: %v", walk, err)
		}
		bad := func(label string, journal []effect.JournalEntry) {
			t.Helper()
			mutated++
			got, err := effect.Replay(id, journal, e.Version())
			if err == nil || !errors.Is(err, effect.ErrJournal) || !reflect.DeepEqual(got, effect.Effect{}) {
				t.Fatalf("walk %d: %s was accepted or returned a usable value: %v", walk, label, err)
			}
		}
		for i := range entries {
			bad(fmt.Sprintf("deleting entry %d", i), append(append([]effect.JournalEntry(nil), entries[:i]...), entries[i+1:]...))
			if i+1 < len(entries) {
				swapped := append([]effect.JournalEntry(nil), entries...)
				swapped[i], swapped[i+1] = swapped[i+1], swapped[i]
				bad(fmt.Sprintf("swapping entries %d and %d", i, i+1), swapped)
			}
		}
	}
	for _, event := range events {
		if applied[event] == 0 {
			t.Fatalf("NOT EXERCISED: no walk applied %s", event)
		}
	}
	t.Logf("OBSERVED: replay round-trip of 1000 live journals (%d entries, %d attempts); %d deleted/swapped variants failed closed; events applied %v",
		entriesTotal, attempts, mutated, applied)
}
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.output)
    os.makedirs(out)  # must not exist
    root = os.getcwd()
    before = {path: sha(path) for path in SOURCES}
    suite = open(SUITE).read()
    model = open(MODEL).read()
    no_load = patch(model, LOAD_REPLAY, "", "load replay")
    no_commit = patch(model, COMMIT_REPLAY, "", "commit replay")
    proposed = patch(patch(suite, *FIELD, "field"), *CASE, "case")
    hooked = lambda text: patch(text, *HOOK, "hook")

    suites = ["-run", "^TestReferenceModelSatisfies", "./conformance/attemptstore"]
    variants = {
        "v0-current": ({}, suites, 0, None),
        "p1-load-without-replay": ({MODEL: no_load}, suites, 0, None),
        "p2-commit-without-replay": ({MODEL: no_commit}, suites, 0, None),
        "c0-proposed-case-current": ({SUITE: proposed, MODEL: hooked(model)}, suites, 0, None),
        "c1-proposed-case-load-without-replay": ({SUITE: proposed, MODEL: hooked(no_load)}, suites, 1,
                                                 "REVIEW: LoadAttempt accepted a projection whose journal is truncated"),
        "c2-proposed-case-commit-without-replay": ({SUITE: proposed, MODEL: hooked(no_commit)}, suites, 1,
                                                   "store admitted work through truncated journal gate"),
        "f1-replay-round-trip": ({"internal/aprime/effect/review_round_trip_test.go": ROUND_TRIP},
                                 ["-run", "^TestReview", "./internal/aprime/effect"], 0, "OBSERVED: replay round-trip"),
    }
    env = dict(os.environ, GOFLAGS="-buildvcs=false")
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    results = []
    for name, (files, selector, expected, diagnostic) in variants.items():
        directory = os.path.join(out, name)
        os.makedirs(directory)
        replace = {}
        for target, text in files.items():
            copy = os.path.join(directory, os.path.basename(target) + ".txt")
            with open(copy, "w") as handle:
                handle.write(text)
            replace[os.path.join(root, target)] = copy
        command = ["go", "test", "-race", "-count=1", "-v"]
        if replace:
            overlay = os.path.join(directory, "overlay.json")
            with open(overlay, "w") as handle:
                json.dump({"Replace": replace}, handle, indent=1)
            command += ["-overlay", overlay]
        command += selector
        started = time.time()
        proc = subprocess.run(command, capture_output=True, text=True, env=env)
        log = proc.stdout + proc.stderr
        with open(os.path.join(directory, "go-test.txt"), "w") as handle:
            handle.write(log)
        ok = (proc.returncode == expected and (diagnostic is None or diagnostic in log)
              and "[build failed]" not in log and "DATA RACE" not in log)
        results.append({"name": name, "command": command, "exit": proc.returncode, "expected_exit": expected,
                        "diagnostic": diagnostic, "as_expected": ok, "fail_lines": log.count("--- FAIL:"),
                        "pass_lines": log.count("--- PASS:"), "seconds": round(time.time() - started, 2)})
        print(f"{name}: exit={proc.returncode} expected={expected} as_expected={ok}")
    after = {path: sha(path) for path in SOURCES}
    summary = {"go": subprocess.run(["go", "version"], capture_output=True, text=True, env=env).stdout.strip(),
               "sources_before": before, "sources_after": after, "sources_unchanged": before == after,
               "results": results, "accepted": all(r["as_expected"] for r in results) and before == after}
    with open(os.path.join(out, "result.json"), "w") as handle:
        json.dump(summary, handle, indent=1)
    print("accepted:", summary["accepted"])
    return 0 if summary["accepted"] else 1


if __name__ == "__main__":
    sys.exit(main())
