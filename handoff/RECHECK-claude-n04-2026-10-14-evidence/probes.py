"""Claude's independent recheck probes of the Codex N-4 change (14.10.2026).

Read-only with respect to the reviewed sources: every variant is a Go -overlay
of the reference model (conformance/attemptstore/suite_test.go); copies end in
.txt. Each variant runs the whole conformance/attemptstore package under -race.
Run from the repository root; DIR must not exist:

    python3 -I -B handoff/RECHECK-claude-n04-2026-10-14-evidence/probes.py --output DIR

v0  current sources. Exit 0; expired-claim-read and expired-claim/* PASS.
q2  my original N-4 probe: LoadAttempt refuses a key whose lease expired.
    Before N-4 the whole package passed with it; now exit 1, FAILs only in the
    new expiry cases.
r1  hidden renewal: LoadAttempt clears the expiry of the key it reads. Exit 1:
    the commit after the read is admitted ("expired claim after read" gate).
k1  expiry relaxes the claim match of a read: while the lease is expired,
    LoadAttempt accepts any worker/epoch of the same scope/identity and returns
    the stored record. The suite's new text says reads check the exact current
    key after expiry too. Expected exit 0 = not detected (hypothesis to test).
k1w k1 for a foreign worker only (epoch must still match). Expected exit 0.
"""

import argparse
import hashlib
import json
import os
import subprocess
import time

MODEL = "conformance/attemptstore/suite_test.go"
CODEX_SOURCES = "handoff/N04-expired-read-codex-2026-10-14-evidence/sources.sha256"

LOAD_KEY = ("\tif record.Key != key {\n\t\treturn app.AttemptSnapshot{}, app.ErrSnapshot\n\t}\n\treturn record, nil\n")
REFUSE_EXPIRED = ("\tif s.expired[slot(key)] {\n\t\treturn app.AttemptSnapshot{}, app.ErrConflict\n\t}\n" + LOAD_KEY)
RENEW = ("\tdelete(s.expired, slot(key))\n" + LOAD_KEY)
LENIENT = ("\tcurrent := record.Key\n\tif s.expired[slot(key)] {\n\t\tcurrent.WorkerID, current.Epoch = key.WorkerID, key.Epoch\n\t}\n"
           "\tif current != key {\n\t\treturn app.AttemptSnapshot{}, app.ErrSnapshot\n\t}\n\treturn record, nil\n")
LENIENT_WORKER = ("\tcurrent := record.Key\n\tif s.expired[slot(key)] {\n\t\tcurrent.WorkerID = key.WorkerID\n\t}\n"
                  "\tif current != key {\n\t\treturn app.AttemptSnapshot{}, app.ErrSnapshot\n\t}\n\treturn record, nil\n")

READ_CASES = ("TestReferenceModelSatisfiesAttemptStoreContract/expired-claim-read",
              "TestReferenceModelSatisfiesQueryRecoveryContract/expired-claim")
TOPS = ("TestReferenceModelSatisfiesAttemptStoreContract", "TestReferenceModelSatisfiesQueryRecoveryContract")

# name -> (edits, expected exit, diagnostic or None, FAILs only in the new expiry cases?)
VARIANTS = [
    ("v0", [], 0, None, False),
    ("q2", [(LOAD_KEY, REFUSE_EXPIRED)], 1, "expired current claim lost inspectable records", True),
    ("r1", [(LOAD_KEY, RENEW)], 1, "store admitted work through expired claim after read gate", True),
    ("k1", [(LOAD_KEY, LENIENT)], 0, None, False),
    ("k1w", [(LOAD_KEY, LENIENT_WORKER)], 0, None, False),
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
    model = open(MODEL).read()
    env = dict(os.environ)
    env["PATH"] = env.get("PATH", "") + ":/usr/local/go/bin"
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    report = {"go": subprocess.run(["go", "version"], capture_output=True, text=True, env=env).stdout.strip(),
              "head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
              "probes_sha256": sha(__file__), "sources_before": before, "variants": []}
    for name, edits, want_exit, diagnostic, only_new in VARIANTS:
        folder = os.path.join(out, name)
        os.makedirs(folder)
        command = ["go", "test", "-buildvcs=false", "-race", "-count=1", "-v"]
        if edits:
            text = model
            for old, new in edits:
                if text.count(old) != 1:
                    raise SystemExit(f"{name}: anchor occurs {text.count(old)} times")
                text = text.replace(old, new)
            path = os.path.join(folder, "suite_test.go.txt")
            open(path, "w").write(text)
            overlay = os.path.join(folder, "overlay.json")
            json.dump({"Replace": {os.path.join(root, MODEL): path}}, open(overlay, "w"), indent=2)
            command.append("-overlay=" + overlay)
        command.append("./conformance/attemptstore")
        wall, mono = time.time(), time.monotonic()
        run = subprocess.run(command, capture_output=True, text=True, env=env)
        wall, mono = time.time() - wall, time.monotonic() - mono
        text = run.stdout + run.stderr
        open(os.path.join(folder, "go-test.txt"), "w").write(text)
        failed = [line.strip().split()[2] for line in text.splitlines() if line.strip().startswith("--- FAIL: ")]
        outside = [f for f in failed if f not in TOPS and not f.startswith(READ_CASES)]
        ok = (run.returncode == want_exit and "[build failed]" not in text and "WARNING: DATA RACE" not in text
              and (diagnostic is None or diagnostic in text) and abs(wall - mono) <= 60)
        if only_new:
            ok = ok and bool(failed) and not outside
        if want_exit == 0:
            ok = ok and "--- PASS: " + READ_CASES[0] + " " in text and "--- PASS: " + READ_CASES[1] + " " in text
        report["variants"].append({"name": name, "exit": run.returncode, "expected_exit": want_exit,
                                   "diagnostic": diagnostic, "failed_tests": failed, "failed_outside_new_cases": outside,
                                   "wall_seconds": round(wall, 1), "monotonic_seconds": round(mono, 1), "as_expected": bool(ok)})
        print(name, run.returncode, "ok" if ok else "UNEXPECTED", flush=True)
    report["sources_after"] = {path: sha(path) for path in sources}
    report["accepted"] = before == report["sources_after"] and all(v["as_expected"] for v in report["variants"])
    json.dump(report, open(os.path.join(out, "result.json"), "w"), indent=2)
    print("accepted:", report["accepted"])


if __name__ == "__main__":
    main()
