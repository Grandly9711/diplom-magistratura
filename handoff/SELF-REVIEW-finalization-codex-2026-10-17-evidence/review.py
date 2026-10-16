#!/usr/bin/env python3
"""Reproduce author-review counterexamples before fixes, then check them again.

No repository code is edited. Overlay tests show impossible actor history;
another overlay emulates an adapter dropping complete previous Attempts while
rebasing the last one's versions. Before repair the latter passes the old suite.
Only semantic failures count. This remains an author review of metadata/model
behavior, not independent acceptance, real credentials or PostgreSQL evidence.
"""

import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP = "internal/aprime/application/finalization_queries.go"
TESTS = "internal/aprime/application/finalization_queries_test.go"
MODEL = "conformance/finalizationstore/model_test.go"
ACTOR_TEST = r'''
// TestWitnessFinalizationActorClaimHistory checks structural claim chronology,
// not actor authentication. Every claim increases epoch in the same scope.
func TestWitnessFinalizationActorClaimHistory(t *testing.T) {
    for _, name := range []string{"future-epoch", "other-worker-same-epoch", "older-actor"} {
        t.Run(name, func(t *testing.T) {
            r, key, gate := finalizationFixture(t, false, false)
            switch name {
            case "future-epoch":
                r.snapshot.Record.Epoch = key.Epoch + 1
            case "other-worker-same-epoch":
                r.snapshot.Record.WorkerID = "other-holder-same-epoch"
            case "older-actor":
                key.Epoch++
                key.WorkerID = "new-current-holder"
                r.snapshot.Work.Key = key
            }
            got, err := finalizationQuery(t, r).ReadWitnessFinalization(context.Background(), key, gate, "final-attempt")
            if name == "older-actor" {
                if err != nil || got.Snapshot.Record != r.snapshot.Record {
                    t.Fatalf("valid earlier actor was hidden or rewritten: %v", err)
                }
            } else {
                if !errors.Is(err, app.ErrSnapshot) {
                    t.Fatalf("claim history inconsistent actor accepted: %v", err)
                }
                noFinalization(t, got)
            }
        })
    }
}
'''

PREFIX_MUTANT = '''	// REVIEW MUTANT: discard whole previous Attempts and rebase counters.
	last := 0
	for i, entry := range snapshot.Journal {
		if entry.Kind == effect.BeginAttemptEntry { last = i }
	}
	if last > 0 {
		snapshot.Journal = slices.Clone(snapshot.Journal[last:])
		for i := range snapshot.Journal { snapshot.Journal[i].EffectVersion -= int64(last) }
		rebased, err := effect.Replay(key.Identity, snapshot.Journal, int64(len(snapshot.Journal)))
		if err != nil { return app.WitnessFinalizationSnapshot{}, err }
		snapshot.Work.Effect = rebased
		if snapshot.Record.Command.ID != "" {
			snapshot.Record.Command.ExpectedEffectVersion -= int64(last)
			snapshot.Record.EffectVersion -= int64(last)
		}
	}
'''


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs():
    manifest = json.loads((HERE / "before.json").read_text())
    paths = set(manifest["inputs"]) - {p for p in manifest["inputs"] if p.endswith(".md")}
    paths.update(str(p.relative_to(ROOT)) for p in (ROOT / "conformance/finalizationstore").glob("*.go"))
    paths.add(str(Path(__file__).resolve().relative_to(ROOT)))
    return {p: sha((ROOT / p).read_bytes()) for p in sorted(paths)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--phase", choices=["before", "after"], required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    before = inputs()
    report = {"accepted": False, "phase": args.phase, "inputs_before": before, "cases": []}
    env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache")

    def run(name, replacements, package, selection, expected, diagnostic):
        with tempfile.TemporaryDirectory(prefix="aprime-self-review-") as temp:
            temp = Path(temp)
            overlay = {}
            for index, (relative, changed) in enumerate(replacements.items()):
                source = (ROOT / relative).read_text()
                target = temp / (str(index) + ".go")
                target.write_text(changed)
                overlay[str(ROOT / relative)] = str(target)
                (out / (name + "-" + str(index) + ".diff")).write_text("".join(difflib.unified_diff(source.splitlines(True), changed.splitlines(True), fromfile=relative, tofile=name + ".go")))
            mapping = temp / "overlay.json"
            mapping.write_text(json.dumps({"Replace": overlay}))
            command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "-overlay", str(mapping), "-run", selection, package]
            result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
            output = result.stdout + result.stderr
            (out / (name + ".log")).write_text(output)
            passed = result.returncode == expected and diagnostic in output
            passed = passed and not any(s in output for s in ["[build failed]", "WARNING: DATA RACE", "panic:", "test timed out", "fixture setup:", "--- SKIP:"])
            if expected == 1:
                passed = passed and "--- FAIL: " in output
            report["cases"].append({"name": name, "command": command, "exit_code": result.returncode,
                                    "expected_exit_code": expected, "diagnostic": diagnostic, "passed": passed,
                                    "overlay_sha256": {p: sha(s.encode()) for p, s in replacements.items()}})
            print(name + (": expected result" if passed else ": REJECTED"), flush=True)
            assert passed, "wrong result: " + name

    try:
        tests = (ROOT / TESTS).read_text()
        if "func TestWitnessFinalizationActorClaimHistory(" not in tests:
            tests += ACTOR_TEST
        expected = 1 if args.phase == "before" else 0
        run("actor-history", {TESTS: tests}, "./internal/aprime/application", "^TestWitnessFinalizationActorClaimHistory$", expected,
            "claim history inconsistent actor accepted" if expected else "--- PASS: TestWitnessFinalizationActorClaimHistory ")
        model = (ROOT / MODEL).read_text()
        anchor = "\treturn snapshot, nil\n"
        assert model.count(anchor) == 1
        run("whole-attempt-prefix-dropped", {MODEL: model.replace(anchor, PREFIX_MUTANT + anchor)},
            "./conformance/finalizationstore", "^TestReferenceModelSatisfiesFinalizationReadContract$",
            0 if args.phase == "before" else 1,
            "--- PASS: TestReferenceModelSatisfiesFinalizationReadContract " if args.phase == "before" else "raw read lost exact historical context")
        if args.phase == "after":
            source = (ROOT / APP).read_text()
            for name, needle, selection in [
                ("future-epoch-guard-removed", "r.Epoch > key.Epoch || ", "future-epoch"),
                ("same-epoch-actor-guard-removed", "(r.Epoch == key.Epoch && r.WorkerID != key.WorkerID) || ", "other-worker-same-epoch"),
            ]:
                assert source.count(needle) == 1, name
                run(name, {APP: source.replace(needle, "")}, "./internal/aprime/application",
                    "^TestWitnessFinalizationActorClaimHistory$/^" + selection + "$", 1,
                    "claim history inconsistent actor accepted")
        report["accepted"] = True
    except Exception as exc:
        report["failure"] = str(exc)
    finally:
        report["inputs_after"] = inputs()
        report["sources_unchanged"] = before == report["inputs_after"]
        report["accepted"] = report["accepted"] and report["sources_unchanged"]
        (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(0 if report["accepted"] else 1)


if __name__ == "__main__":
    main()
