"""Is the restore step of substituted-journal-at-use load-bearing? (Claude, 14.10.2026)

Removes only the restore/positive-control block from the new case (suite.go
overlay) and runs the whole conformance/attemptstore package under -race:

n0   current model. Exit 0: the shortened case is still valid.
nkc  probes.py kc (commit-only replay cache). Exit 0 expected: without the
     restore step the stale cache goes unnoticed, so the block is load-bearing.
nk   probes.py k (load+commit cache). Exit 1 expected, load diagnostic: the
     load oracle alone still sees this one.

Run from the repository root; DIR must not exist:

    python3 -I -B handoff/RECHECK-claude-rp02-2026-10-14-evidence/restore-control.py --output DIR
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
RESTORE = ("\t\t\t\t// Restoring entries must restore valid work, without repairing\n"
           "\t\t\t\t// cached projections or changing the original versions/claim.\n"
           "\t\t\t\tmustSetup(t, f.SetJournal(ctx, s.Key, s.journal))\n"
           "\t\t\t\tcheckRecoveryRecords(t, ctx, f, s, neighbor)\n"
           "\t\t\t\tloaded, err = f.Store.LoadAttempt(ctx, s.Key)\n"
           "\t\t\t\tif err != nil || !reflect.DeepEqual(s.AttemptSnapshot, loaded) {\n"
           "\t\t\t\t\tt.Fatalf(\"restored substituted journal did not restore valid load: %v\", err)\n"
           "\t\t\t\t}\n"
           "\t\t\t\tcommitAndCheck(t, ctx, f, s, \"new-attempt\")\n"
           "\t\t\t\tcheckRecoveryRecords(t, ctx, f, neighbor)\n")
VARIANTS = [("n0", None, 0, None), ("nkc", "kc", 0, None), ("nk", "k", 1, P["LOAD_SUB"])]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.output)
    os.makedirs(out)
    root = os.getcwd()
    sources = [P["SUITE"], P["MODEL"]]
    before = {path: P["sha"](path) for path in sources}
    suite = P["patch"](open(P["SUITE"]).read(), RESTORE, "", "restore block")
    model = open(P["MODEL"]).read()
    env = dict(os.environ)
    env["PATH"] = env.get("PATH", "") + ":/usr/local/go/bin"
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    report = {"script_sha256": P["sha"](__file__), "probes_sha256": P["sha"](os.path.join(HERE, "probes.py")),
              "sources_before": before, "variants": []}
    for name, edits, want_exit, diagnostic in VARIANTS:
        folder = os.path.join(out, name)
        os.makedirs(folder)
        path = os.path.join(folder, "suite.go.txt")
        open(path, "w").write(suite)
        replace = {os.path.join(root, P["SUITE"]): path}
        if edits:
            text = model
            for old, new in P["EDITS"][edits]:
                text = P["patch"](text, old, new, name)
            path = os.path.join(folder, "suite_test.go.txt")
            open(path, "w").write(text)
            replace[os.path.join(root, P["MODEL"])] = path
        overlay = os.path.join(folder, "overlay.json")
        json.dump({"Replace": replace}, open(overlay, "w"), indent=2)
        command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v", "-overlay=" + overlay,
                   "./conformance/attemptstore"]
        wall, mono = time.time(), time.monotonic()
        run = subprocess.run(command, capture_output=True, text=True, env=env)
        wall, mono = time.time() - wall, time.monotonic() - mono
        text = run.stdout + run.stderr
        open(os.path.join(folder, "go-test.txt"), "w").write(text)
        failed = [line.strip().split()[2] for line in text.splitlines() if line.strip().startswith("--- FAIL: ")]
        ok = (run.returncode == want_exit and "[build failed]" not in text and "WARNING: DATA RACE" not in text
              and (diagnostic is None or diagnostic in text) and abs(wall - mono) <= 60)
        if want_exit == 0:
            ok = ok and all(f"--- PASS: {test} " in text for test in P["SUBTESTS"])
        report["variants"].append({"name": name, "model": edits, "exit": run.returncode, "expected_exit": want_exit,
                                   "diagnostic": diagnostic, "failed_tests": failed, "as_expected": bool(ok)})
        print(name, run.returncode, "ok" if ok else "UNEXPECTED", flush=True)
    report["sources_after"] = {path: P["sha"](path) for path in sources}
    report["accepted"] = before == report["sources_after"] and all(v["as_expected"] for v in report["variants"])
    json.dump(report, open(os.path.join(out, "result.json"), "w"), indent=2)
    print("accepted:", report["accepted"])


if __name__ == "__main__":
    main()
