"""Reproducers for Claude's review of the Codex application/store slice (09.10.2026).

Read-only with respect to the reviewed sources: every variant is a Go -overlay
built from the current files, so tracked sources are never edited. Run from the
repository root:

    python3 -I -B handoff/REVIEW-claude-application-store-2026-10-09-evidence/repro.py --output DIR

DIR must not exist. The script records SHA-256 of the reviewed sources before
and after, every command with its exit code, and writes result.json.

AP-01  conformance suite gap: Run() does not detect an adapter that skips the
       commit-time Placement/Plan check. s0 = current suite on a model without
       that check (expected exit 0, the gap). s1 = proposed placement-at-commit
       case on the current model (expected exit 0). s2 = the same case on the
       model without the check (expected exit 1, named diagnostic).
       s3/s4 = two further model gates (Plan<->Effect identity, Operation.ID)
       removed from the current suite (expected exit 0: structural, untested).
AP-02  Effect rehydration: two different event logs of one attempt yield
       DeepEqual Effect values, so a seed snapshot does not determine the log
       an adapter would have to persist (expected exit 0 with OBSERVED line).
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
    "conformance/attemptstore/commit_recovery.go",
    "conformance/attemptstore/commit_recovery_test.go",
    "internal/aprime/application/ports.go",
    "internal/aprime/application/attempts.go",
    "internal/aprime/application/queries.go",
    "internal/aprime/effect/aggregate.go",
    "internal/aprime/plan/plan.go",
    "internal/aprime/target/spec.go",
]


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def patch(text, old, new, name):
    if text.count(old) != 1:
        raise SystemExit(f"anchor for {name} not unique: {text.count(old)}")
    return text.replace(old, new)


SUITE_HOOK = (
    "\tExpireClaim  func(context.Context, app.AttemptKey) error\n}",
    "\tExpireClaim  func(context.Context, app.AttemptKey) error\n"
    "\t// SetPlacement repoints the scoped placement record without touching the\n"
    "\t// Operation/Effect versions, as a placement change does not bump them.\n"
    "\tSetPlacement func(context.Context, app.AttemptKey, app.Placement) error\n}",
)
SUITE_OPEN = (
    "f.ReplaceClaim == nil || f.ExpireClaim == nil {",
    "f.ReplaceClaim == nil || f.ExpireClaim == nil || f.SetPlacement == nil {",
)
SUITE_CASE = (
    '\tt.Run("operation-cas", func(t *testing.T) {',
    '\tt.Run("placement-at-commit", func(t *testing.T) {\n'
    "\t\tfor _, change := range []struct {\n"
    "\t\t\tname   string\n"
    "\t\t\tchange func(*app.Placement)\n"
    "\t\t}{\n"
    '\t\t\t{"cluster", func(p *app.Placement) { p.ClusterIdentity = "another-cluster" }},\n'
    '\t\t\t{"namespace", func(p *app.Placement) { p.Namespace = "another-namespace" }},\n'
    '\t\t\t{"deployment", func(p *app.Placement) { p.Deployment = "another-deployment" }},\n'
    "\t\t} {\n"
    "\t\t\tt.Run(change.name, func(t *testing.T) {\n"
    "\t\t\t\ts := seed(t, 1)\n"
    "\t\t\t\tf, ctx := open(t, factory, s)\n"
    "\t\t\t\tplaced := s.Placement\n"
    "\t\t\t\tchange.change(&placed)\n"
    "\t\t\t\tmustSetup(t, f.SetPlacement(ctx, s.Key, placed))\n"
    "\t\t\t\t// Fresh tokens: only the placement relationship can refuse this commit.\n"
    '\t\t\t\trejected(t, ctx, f, s.Key, command(inspect(t, ctx, f, s.Key), "new-attempt"), nil, "placement")\n'
    "\t\t\t})\n"
    "\t\t}\n"
    "\t})\n"
    '\tt.Run("operation-cas", func(t *testing.T) {',
)
MODEL_HOOK = (
    "\t\tExpireClaim: func(ctx context.Context, key app.AttemptKey) error {\n"
    "\t\t\ts.mu.Lock()\n"
    "\t\t\tdefer s.mu.Unlock()\n"
    "\t\t\ts.expired[slot(key)] = true\n"
    "\t\t\treturn nil\n"
    "\t\t}}",
    "\t\tExpireClaim: func(ctx context.Context, key app.AttemptKey) error {\n"
    "\t\t\ts.mu.Lock()\n"
    "\t\t\tdefer s.mu.Unlock()\n"
    "\t\t\ts.expired[slot(key)] = true\n"
    "\t\t\treturn nil\n"
    "\t\t},\n"
    "\t\tSetPlacement: func(ctx context.Context, key app.AttemptKey, placement app.Placement) error {\n"
    "\t\t\ts.mu.Lock()\n"
    "\t\t\tdefer s.mu.Unlock()\n"
    "\t\t\trecord, ok := s.records[slot(key)]\n"
    "\t\t\tif !ok {\n"
    "\t\t\t\treturn app.ErrSnapshot\n"
    "\t\t\t}\n"
    "\t\t\trecord.Placement = placement\n"
    "\t\t\ts.records[slot(key)] = record\n"
    "\t\t\treturn nil\n"
    "\t\t}}",
)
DROP_PLACEMENT = (
    "\tfields := metadata.Target.Fields()\n"
    "\tif record.Placement != (app.Placement{ClusterIdentity: fields.ClusterIdentity,\n"
    "\t\tNamespace: fields.Namespace, Deployment: fields.Name}) {\n"
    "\t\treturn app.ErrSnapshot\n"
    "\t}\n",
    "",
)
DROP_PLAN_EFFECT = (
    "\tif err := record.Plan.MatchesEffect(record.Effect); err != nil {\n\t\treturn err\n\t}\n",
    "",
)
DROP_OPERATION_ID = (
    "\tif record.Operation.ID != c.Key.Identity.OperationID {\n\t\treturn app.ErrSnapshot\n\t}\n",
    "",
)

HISTORY_TEST = '''package effect_test

import (
	"reflect"
	"testing"

	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// Two event logs that differ only in basis-free events reach equal Effect values.
func TestReviewSnapshotDoesNotDetermineEventLog(t *testing.T) {
	id := effect.Identity{OperationID: "operation", EffectID: "effect", PlanID: "plan"}
	replay := func(events ...attempt.Event) effect.Effect {
		e, err := effect.New(id)
		if err == nil {
			e, err = e.BeginAttempt("attempt-1")
		}
		kinds := map[attempt.Event]effect.BasisKind{attempt.GuardAllow: effect.GuardDecisionRecord,
			attempt.DispatchCommitted: effect.AuthorizedCommandRecord, attempt.NoEffectProven: effect.NoEffectProofRecord}
		for _, event := range events {
			if err != nil {
				t.Fatal(err)
			}
			input := effect.Input{Event: event}
			if kind := kinds[event]; kind != "" {
				input.Basis = effect.Basis{Kind: kind, Reference: string(event),
					Binding: effect.Binding{Identity: id, AttemptID: "attempt-1"}}
			}
			if event == attempt.GuardAllow {
				input.ReservationRef = "reservation"
			}
			e, err = e.Advance("attempt-1", input)
		}
		if err != nil {
			t.Fatal(err)
		}
		return e
	}
	reconciledTwice := replay(attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
		attempt.ReconciliationStarted, attempt.StillUnknown, attempt.ReconciliationStarted, attempt.NoEffectProven)
	waitedTwice := replay(attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
		attempt.ObserveOrWait, attempt.ObserveOrWait, attempt.ReconciliationStarted, attempt.NoEffectProven)
	if !reflect.DeepEqual(reconciledTwice, waitedTwice) {
		t.Fatal("NOT OBSERVED: the snapshot distinguishes the two logs")
	}
	t.Logf("OBSERVED: two distinct 7-event logs give one Effect value: version=%d attempts=%+v",
		reconciledTwice.Version(), reconciledTwice.Attempts())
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

    suite_case = suite
    for anchor in (SUITE_HOOK, SUITE_OPEN, SUITE_CASE):
        suite_case = patch(suite_case, *anchor, "suite case")
    model_hook = patch(model, *MODEL_HOOK, "model hook")

    def without(text, drop, name):
        return patch(text, *drop, name)

    variants = {
        "s0-current-suite-model-without-placement": {MODEL: without(model, DROP_PLACEMENT, "s0")},
        "s1-placement-case-current-model": {SUITE: suite_case, MODEL: model_hook},
        "s2-placement-case-model-without-placement": {SUITE: suite_case, MODEL: without(model_hook, DROP_PLACEMENT, "s2")},
        "s3-current-suite-model-without-plan-effect": {MODEL: without(model, DROP_PLAN_EFFECT, "s3")},
        "s4-current-suite-model-without-operation-id": {MODEL: without(model, DROP_OPERATION_ID, "s4")},
        "h1-effect-history-equivalence": {"internal/aprime/effect/review_history_test.go": HISTORY_TEST},
    }
    expected = {"s0-current-suite-model-without-placement": 0, "s1-placement-case-current-model": 0,
                "s2-placement-case-model-without-placement": 1, "s3-current-suite-model-without-plan-effect": 0,
                "s4-current-suite-model-without-operation-id": 0, "h1-effect-history-equivalence": 0}
    diagnostics = {"s2-placement-case-model-without-placement": "store admitted work through placement gate",
                   "h1-effect-history-equivalence": "OBSERVED: two distinct 7-event logs"}
    env = dict(os.environ, GOFLAGS="-buildvcs=false")
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    results = []
    for name, files in variants.items():
        directory = os.path.join(out, name)
        os.makedirs(directory)
        replace = {}
        for target, text in files.items():
            # .txt keeps copies out of ./... package discovery in the repository gate.
            copy = os.path.join(directory, os.path.basename(target) + ".txt")
            with open(copy, "w") as handle:
                handle.write(text)
            replace[os.path.join(root, target)] = copy
        overlay = os.path.join(directory, "overlay.json")
        with open(overlay, "w") as handle:
            json.dump({"Replace": replace}, handle, indent=1)
        package = "./internal/aprime/effect" if name.startswith("h1") else "./conformance/attemptstore"
        run = "TestReview" if name.startswith("h1") else "TestReferenceModelSatisfiesAttemptStoreContract"
        command = ["go", "test", "-race", "-count=1", "-v", "-overlay", overlay, "-run", run, package]
        started = time.time()
        proc = subprocess.run(command, capture_output=True, text=True, env=env)
        log = proc.stdout + proc.stderr
        with open(os.path.join(directory, "go-test.txt"), "w") as handle:
            handle.write(log)
        want = diagnostics.get(name)
        ok = proc.returncode == expected[name] and (want is None or want in log) and "[build failed]" not in log \
            and "DATA RACE" not in log
        results.append({"name": name, "command": command, "exit": proc.returncode, "expected_exit": expected[name],
                        "diagnostic": want, "as_expected": ok, "seconds": round(time.time() - started, 2)})
        print(f"{name}: exit={proc.returncode} expected={expected[name]} as_expected={ok}")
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
