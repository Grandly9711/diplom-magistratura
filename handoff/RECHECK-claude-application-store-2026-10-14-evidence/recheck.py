"""Claude's recheck of the Codex AP-01/AP-02 response (14.10.2026).

Read-only with respect to the reviewed sources: every variant is a Go -overlay
built from the current files; copies end in .txt so the repository gate does
not build them. Run from the repository root:

    python3 -I -B handoff/RECHECK-claude-application-store-2026-10-14-evidence/recheck.py --output DIR

DIR must not exist. The script records SHA-256 of the reviewed sources before
and after, every command with its exit code, and writes result.json.

b0  current suite on the current model (expected exit 0).
r1  AP-01 kill: current suite on a model without the commit-time Placement
    check (expected exit 1, three named placement-at-commit FAILs).
r2  masking probe: r1 plus a SetPlacement fixture that also expires the claim.
    The refusal then comes from the lease gate and r2 survives (expected exit 0).
r3  proposed positive control (restore placement, then a valid commit) on the
    current model (expected exit 0).
r4  the same control on the r2 model (expected exit 1, "valid commit refused").
s3/s4  Plan<->Effect and Operation.ID gates removed: still not detected by Run
    (expected exit 0); the README now states this.
h1  AP-02: two distinct event logs still give one Effect value (expected exit 0
    with an OBSERVED line); the README now records this as an open contract.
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
    "conformance/attemptstore/README.md",
    "conformance/attemptstore/doc.go",
    "conformance/attemptstore/commit_recovery.go",
    "conformance/attemptstore/commit_recovery_test.go",
    "conformance/attemptstore/query_recovery.go",
    "conformance/attemptstore/query_recovery_test.go",
    "internal/aprime/application/ports.go",
    "internal/aprime/application/attempts.go",
    "internal/aprime/application/queries.go",
    "internal/aprime/effect/aggregate.go",
    "internal/aprime/plan/plan.go",
    "internal/aprime/target/spec.go",
]
PLACEMENT_SUBTESTS = ["cluster", "namespace", "deployment"]


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def patch(text, old, new, name):
    if text.count(old) != 1:
        raise SystemExit(f"anchor for {name} not unique: {text.count(old)}")
    return text.replace(old, new)


DROP_PLACEMENT = (
    "\tfields := metadata.Target.Fields()\n"
    "\tif record.Placement != (app.Placement{ClusterIdentity: fields.ClusterIdentity,\n"
    "\t\tNamespace: fields.Namespace, Deployment: fields.Name}) {\n"
    "\t\treturn app.ErrSnapshot\n"
    "\t}\n",
    "",
)
# A fixture that loses the lease while repointing placement. Snapshots do not
# carry lease state, so the suite's DeepEqual guard cannot see this.
MASK_HOOK = (
    "\t\t\trecord.Placement = placement\n",
    "\t\t\trecord.Placement = placement\n\t\t\ts.expired[slot(key)] = true\n",
)
CONTROL = (
    '\t\t\t\t\tt.Fatal("placement fault or rejected commit changed the neighboring scope")\n'
    "\t\t\t\t}\n",
    '\t\t\t\t\tt.Fatal("placement fault or rejected commit changed the neighboring scope")\n'
    "\t\t\t\t}\n"
    "\t\t\t\t// Positive control: the original placement commits again, so the\n"
    "\t\t\t\t// refusal above came from the placement relationship, not the hook.\n"
    "\t\t\t\tmustSetup(t, f.SetPlacement(ctx, s.Key, s.Placement))\n"
    '\t\t\t\tcommitAndCheck(t, ctx, f, s, "new-attempt")\n',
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

    no_placement = patch(model, *DROP_PLACEMENT, "drop placement")
    masked = patch(no_placement, *MASK_HOOK, "mask hook")
    controlled = patch(suite, *CONTROL, "positive control")

    variants = {
        "b0-current": {},
        "r1-model-without-placement": {MODEL: no_placement},
        "r2-masked-by-lease": {MODEL: masked},
        "r3-control-current-model": {SUITE: controlled},
        "r4-control-masked-model": {SUITE: controlled, MODEL: masked},
        "s3-model-without-plan-effect": {MODEL: patch(model, *DROP_PLAN_EFFECT, "s3")},
        "s4-model-without-operation-id": {MODEL: patch(model, *DROP_OPERATION_ID, "s4")},
        "h1-effect-history-equivalence": {"internal/aprime/effect/review_history_test.go": HISTORY_TEST},
    }
    expected = {"b0-current": 0, "r1-model-without-placement": 1, "r2-masked-by-lease": 0,
                "r3-control-current-model": 0, "r4-control-masked-model": 1,
                "s3-model-without-plan-effect": 0, "s4-model-without-operation-id": 0,
                "h1-effect-history-equivalence": 0}
    diagnostics = {"r1-model-without-placement": "store admitted work through placement gate",
                   "r4-control-masked-model": "valid commit refused",
                   "h1-effect-history-equivalence": "OBSERVED: two distinct 7-event logs"}
    named_fails = {
        "r1-model-without-placement": [
            f"--- FAIL: TestReferenceModelSatisfiesAttemptStoreContract/placement-at-commit/{name}"
            for name in PLACEMENT_SUBTESTS],
        "r4-control-masked-model": [
            f"--- FAIL: TestReferenceModelSatisfiesAttemptStoreContract/placement-at-commit/{name}"
            for name in PLACEMENT_SUBTESTS],
    }
    env = dict(os.environ, GOFLAGS="-buildvcs=false")
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    results = []
    for name, files in variants.items():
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
        if name.startswith("h1"):
            command += ["-run", "TestReview", "./internal/aprime/effect"]
        else:
            command += ["-run", "TestReferenceModelSatisfiesAttemptStoreContract", "./conformance/attemptstore"]
        started = time.time()
        proc = subprocess.run(command, capture_output=True, text=True, env=env)
        log = proc.stdout + proc.stderr
        with open(os.path.join(directory, "go-test.txt"), "w") as handle:
            handle.write(log)
        want = diagnostics.get(name)
        missing = [line for line in named_fails.get(name, []) if line not in log]
        ok = (proc.returncode == expected[name] and (want is None or want in log) and not missing
              and "[build failed]" not in log and "DATA RACE" not in log)
        results.append({"name": name, "command": command, "exit": proc.returncode, "expected_exit": expected[name],
                        "diagnostic": want, "missing_named_fails": missing, "as_expected": ok,
                        "seconds": round(time.time() - started, 2)})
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
