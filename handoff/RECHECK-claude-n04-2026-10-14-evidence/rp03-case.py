"""RP-03 proposed case: an expired claim is read only with its exact key (Claude, 14.10.2026).

Adds the case CASE to conformance/attemptstore/suite.go through an overlay,
right before retry-gates-at-commit, and runs the whole package under -race:

s0  current model. Exit 0: the case is valid for a correct store.
s1  probes.py k1 (expiry relaxes worker and epoch). Exit 1, case diagnostic.
s2  probes.py k1w (expiry relaxes the worker only). Exit 1, case diagnostic.

Run from the repository root; DIR must not exist:

    python3 -I -B handoff/RECHECK-claude-n04-2026-10-14-evidence/rp03-case.py --output DIR
"""

import argparse
import hashlib
import json
import os
import runpy
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
P = runpy.run_path(os.path.join(HERE, "probes.py"))
SUITE = "conformance/attemptstore/suite.go"
ANCHOR = '\tt.Run("retry-gates-at-commit", func(t *testing.T) {\n'
CASE = '''\tt.Run("review-expired-foreign-key-read", func(t *testing.T) {
\t\t// Expiry keeps reads under the exact current key only: another worker
\t\t// or epoch of the same scope/identity stays refused with no snapshot.
\t\ts, neighbor := seed(t, 1), seed(t, 2)
\t\tf, ctx := open(t, factory, s, neighbor)
\t\tmustSetup(t, f.ExpireClaim(ctx, s.Key))
\t\tfor _, change := range []struct {
\t\t\tname   string
\t\t\tworker string
\t\t\tepoch  int64
\t\t}{
\t\t\t{"foreign-worker", "controller-2", s.Key.Epoch},
\t\t\t{"older-epoch", s.Key.WorkerID, s.Key.Epoch - 1},
\t\t\t{"newer-epoch", s.Key.WorkerID, s.Key.Epoch + 1},
\t\t} {
\t\t\tkey := s.Key
\t\t\tkey.WorkerID, key.Epoch = change.worker, change.epoch
\t\t\tloaded, err := f.Store.LoadAttempt(ctx, key)
\t\t\tif err == nil || !reflect.DeepEqual(app.AttemptSnapshot{}, loaded) {
\t\t\t\tt.Fatalf("REVIEW: expiry admitted a %s read of the current claim or exposed a result: %v", change.name, err)
\t\t\t}
\t\t\tcheckRecoveryRecords(t, ctx, f, s, neighbor)
\t\t}
\t\tloaded, err := f.Store.LoadAttempt(ctx, s.Key)
\t\tif err != nil || !reflect.DeepEqual(s.AttemptSnapshot, loaded) {
\t\t\tt.Fatalf("REVIEW: expired current claim lost inspectable records after refusals: %v", err)
\t\t}
\t})
''' + ANCHOR
DIAG = "REVIEW: expiry admitted a foreign-worker read of the current claim"
CASE_NAME = "TestReferenceModelSatisfiesAttemptStoreContract/review-expired-foreign-key-read"
VARIANTS = [("s0", None, 0, None), ("s1", "k1", 1, DIAG), ("s2", "k1w", 1, DIAG)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.output)
    os.makedirs(out)
    root = os.getcwd()
    watched = [SUITE, P["MODEL"]]
    before = {path: P["sha"](path) for path in watched}
    suite = open(SUITE).read()
    if suite.count(ANCHOR) != 1:
        raise SystemExit("case anchor not unique")
    suite = suite.replace(ANCHOR, CASE)
    model = open(P["MODEL"]).read()
    edits = {name: e for name, e, *_ in P["VARIANTS"]}
    env = dict(os.environ)
    env["PATH"] = env.get("PATH", "") + ":/usr/local/go/bin"
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    report = {"script_sha256": P["sha"](__file__), "probes_sha256": P["sha"](os.path.join(HERE, "probes.py")),
              "sources_before": before, "variants": []}
    for name, mutant, want_exit, diagnostic in VARIANTS:
        folder = os.path.join(out, name)
        os.makedirs(folder)
        path = os.path.join(folder, "suite.go.txt")
        open(path, "w").write(suite)
        replace = {os.path.join(root, SUITE): path}
        if mutant:
            text = model
            for old, new in edits[mutant]:
                if text.count(old) != 1:
                    raise SystemExit(f"{name}: anchor occurs {text.count(old)} times")
                text = text.replace(old, new)
            path = os.path.join(folder, "suite_test.go.txt")
            open(path, "w").write(text)
            replace[os.path.join(root, P["MODEL"])] = path
        overlay = os.path.join(folder, "overlay.json")
        json.dump({"Replace": replace}, open(overlay, "w"), indent=2)
        command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "-overlay=" + overlay, "./conformance/attemptstore"]
        wall, mono = time.time(), time.monotonic()
        run = subprocess.run(command, capture_output=True, text=True, env=env)
        wall, mono = time.time() - wall, time.monotonic() - mono
        text = run.stdout + run.stderr
        open(os.path.join(folder, "go-test.txt"), "w").write(text)
        failed = [line.strip().split()[2] for line in text.splitlines() if line.strip().startswith("--- FAIL: ")]
        ok = (run.returncode == want_exit and "[build failed]" not in text and "WARNING: DATA RACE" not in text
              and (diagnostic is None or diagnostic in text) and abs(wall - mono) <= 60)
        if want_exit == 0:
            ok = ok and "--- PASS: " + CASE_NAME + " " in text
        else:
            ok = ok and all(f in (CASE_NAME, CASE_NAME.split("/")[0]) for f in failed)
        report["variants"].append({"name": name, "model": mutant, "exit": run.returncode, "expected_exit": want_exit,
                                   "diagnostic": diagnostic, "failed_tests": failed, "as_expected": bool(ok)})
        print(name, run.returncode, "ok" if ok else "UNEXPECTED", flush=True)
    report["sources_after"] = {path: P["sha"](path) for path in watched}
    report["accepted"] = before == report["sources_after"] and all(v["as_expected"] for v in report["variants"])
    json.dump(report, open(os.path.join(out, "result.json"), "w"), indent=2)
    print("accepted:", report["accepted"])


if __name__ == "__main__":
    main()
