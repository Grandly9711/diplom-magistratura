"""Claude's independent recheck probes of the Codex RP-03 fix (15.10.2026).

Read-only with respect to the reviewed sources: every variant is a Go -overlay
of the reference model (and, for c1, of suite.go); copies end in .txt. Each
variant runs the whole conformance/attemptstore package under -race. Model
edits k1, k1w, q2 and r1 are imported verbatim from my N-4 probes.py. Run from
the repository root; DIR must not exist:

    python3 -I -B handoff/RECHECK-claude-rp03-2026-10-15-evidence/probes.py --output DIR

v0  current sources. Exit 0; expired-claim-key/* PASS.
k1  expiry relaxes the worker/epoch match of reads. Exit 1, FAILs only in
    expired-claim-key/* (all three inputs).
k1w expiry relaxes the worker only. Exit 1, FAIL only in
    expired-claim-key/foreign-worker.
q2  N-4: reads refused once the lease expired. Still exit 1.
r1  N-4: a read renews the lease. Still exit 1.
k7  new: an expired-interval "read session": once the exact current key has
    read after expiry, later reads by any worker/epoch of the same Effect are
    served. The new case reads a foreign key only before the exact key, so
    expected exit 0 = not detected (hypothesis).
c1  the RP-03 case with one more foreign read after the exact read, on k7.
    Exit 1: the strengthened case detects k7.
c0  the same strengthened case on the current model. Exit 0.
"""

import argparse
import hashlib
import json
import os
import runpy
import subprocess
import time

N04 = runpy.run_path("handoff/RECHECK-claude-n04-2026-10-14-evidence/probes.py")
MODEL, SUITE = N04["MODEL"], "conformance/attemptstore/suite.go"
CODEX_SOURCES = "handoff/RP03-expired-key-codex-2026-10-14-evidence/sources.sha256"
EDITS = {name: edits for name, edits, *_ in N04["VARIANTS"]}

STRUCT = "\texpired map[recordKey]bool\n}\n"
SESSION_STRUCT = "\texpired map[recordKey]bool\n\tsession map[recordKey]bool\n}\n"
SESSION = ("\tcurrent := record.Key\n"
           "\tif s.expired[slot(key)] && s.session[slot(key)] {\n\t\tcurrent.WorkerID, current.Epoch = key.WorkerID, key.Epoch\n\t}\n"
           "\tif current != key {\n\t\treturn app.AttemptSnapshot{}, app.ErrSnapshot\n\t}\n"
           "\tif s.expired[slot(key)] {\n\t\tif s.session == nil {\n\t\t\ts.session = map[recordKey]bool{}\n\t\t}\n"
           "\t\ts.session[slot(key)] = true\n\t}\n\treturn record, nil\n")
EDITS["k7"] = [(STRUCT, SESSION_STRUCT), (N04["LOAD_KEY"], SESSION)]

EXACT_READ = ("\t\t\t\tloaded, err = f.Store.LoadAttempt(ctx, s.Key)\n"
              "\t\t\t\tif err != nil || !reflect.DeepEqual(s.AttemptSnapshot, loaded) {\n"
              "\t\t\t\t\tt.Fatalf(\"expired current key lost inspectable records after a foreign read: %v\", err)\n"
              "\t\t\t\t}\n\t\t\t\tcheckRecoveryRecords(t, ctx, f, s, neighbor)\n")
SECOND_FOREIGN = (EXACT_READ +
                  "\t\t\t\tif loaded, err := f.Store.LoadAttempt(ctx, wrong); err == nil || !reflect.DeepEqual(app.AttemptSnapshot{}, loaded) {\n"
                  "\t\t\t\t\tt.Fatal(\"REVIEW: after an exact read, expiry admitted a foreign claim key\")\n"
                  "\t\t\t\t}\n\t\t\t\tcheckRecoveryRecords(t, ctx, f, s, neighbor)\n")

CASE = "TestReferenceModelSatisfiesAttemptStoreContract/expired-claim-key"
TOP = "TestReferenceModelSatisfiesAttemptStoreContract"
DENIAL = "expiry admitted a foreign claim key or exposed a snapshot"

# name -> (model edits, strengthened suite?, expected exit, diagnostic, allowed FAIL prefixes or None)
VARIANTS = [
    ("v0", None, False, 0, None, None),
    ("k1", "k1", False, 1, DENIAL, [CASE]),
    ("k1w", "k1w", False, 1, DENIAL, [CASE + "/foreign-worker"]),
    ("q2", "q2", False, 1, "expired current claim lost inspectable records", None),
    ("r1", "r1", False, 1, "store admitted work through expired claim after read gate", None),
    ("k7", "k7", False, 0, None, None),
    ("c1", "k7", True, 1, "REVIEW: after an exact read, expiry admitted a foreign claim key", [CASE]),
    ("c0", None, True, 0, None, None),
]


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.output)
    os.makedirs(out)
    root = os.getcwd()
    sources = [line.split("  ", 1)[1].strip() for line in open(CODEX_SOURCES) if line.strip()] + [CODEX_SOURCES]
    before = {path: sha(path) for path in sources}
    model, suite = open(MODEL).read(), open(SUITE).read()
    if suite.count(EXACT_READ) != 1:
        raise SystemExit("strengthening anchor not unique")
    strengthened = suite.replace(EXACT_READ, SECOND_FOREIGN)
    env = dict(os.environ)
    env["PATH"] = env.get("PATH", "") + ":/usr/local/go/bin"
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    report = {"go": subprocess.run(["go", "version"], capture_output=True, text=True, env=env).stdout.strip(),
              "head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
              "probes_sha256": sha(__file__), "n04_probes_sha256": sha("handoff/RECHECK-claude-n04-2026-10-14-evidence/probes.py"),
              "sources_before": before, "variants": []}
    for name, edits, strong, want_exit, diagnostic, allowed in VARIANTS:
        folder = os.path.join(out, name)
        os.makedirs(folder)
        replace = {}
        if edits:
            text = model
            for old, new in EDITS[edits]:
                if text.count(old) != 1:
                    raise SystemExit(f"{name}: anchor occurs {text.count(old)} times")
                text = text.replace(old, new)
            path = os.path.join(folder, "suite_test.go.txt")
            open(path, "w").write(text)
            replace[os.path.join(root, MODEL)] = path
        if strong:
            path = os.path.join(folder, "suite.go.txt")
            open(path, "w").write(strengthened)
            replace[os.path.join(root, SUITE)] = path
        command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v"]
        if replace:
            overlay = os.path.join(folder, "overlay.json")
            json.dump({"Replace": replace}, open(overlay, "w"), indent=2)
            command.append("-overlay=" + overlay)
        command.append("./conformance/attemptstore")
        wall, mono = time.time(), time.monotonic()
        run = subprocess.run(command, capture_output=True, text=True, env=env)
        wall, mono = time.time() - wall, time.monotonic() - mono
        text = run.stdout + run.stderr
        open(os.path.join(folder, "go-test.txt"), "w").write(text)
        failed = [line.strip().split()[2] for line in text.splitlines() if line.strip().startswith("--- FAIL: ")]
        ok = (run.returncode == want_exit and "[build failed]" not in text and "WARNING: DATA RACE" not in text
              and (diagnostic is None or diagnostic in text) and abs(wall - mono) <= 60)
        if allowed:
            ok = ok and bool(failed) and all(f in (TOP, CASE) or f.startswith(tuple(allowed)) for f in failed)
        if want_exit == 0:
            ok = ok and all(f"--- PASS: {CASE}/{c} " in text for c in ("foreign-worker", "older-epoch", "newer-epoch"))
        report["variants"].append({"name": name, "model": edits, "strengthened_case": strong, "exit": run.returncode,
                                   "expected_exit": want_exit, "diagnostic": diagnostic, "failed_tests": failed,
                                   "wall_seconds": round(wall, 1), "monotonic_seconds": round(mono, 1), "as_expected": bool(ok)})
        print(name, run.returncode, "ok" if ok else "UNEXPECTED", flush=True)
    report["sources_after"] = {path: sha(path) for path in sources}
    report["accepted"] = before == report["sources_after"] and all(v["as_expected"] for v in report["variants"])
    json.dump(report, open(os.path.join(out, "result.json"), "w"), indent=2)
    print("accepted:", report["accepted"])


if __name__ == "__main__":
    main()
