"""Claude's independent probes of the Codex RunQueryRecovery suite (14.10.2026).

Read-only with respect to the reviewed sources: every variant is a Go -overlay
built from the current files; copies end in .txt so the repository gate does
not build them. Run from the repository root:

    python3 -I -B handoff/RECHECK-claude-application-store-2026-10-14-evidence/query_probes.py --output DIR

DIR must not exist. The script records SHA-256 of the reviewed sources before
and after, every command with its exit code, and writes result.json.

q0  query recovery suite on the current model (expected exit 0).
q1  a reopened runtime client that caches each successful LoadAttempt per key
    (no Codex mutant covers an adapter-side cache). Expected exit 1: every
    closed-work case and claim-change fail by their named diagnostics.
q2  observation, not a defect: the model's LoadAttempt also refuses a key whose
    lease the fixture expired. All three reference suites still pass (expected
    exit 0), so a read under an expired lease is unspecified by the contract.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

CLIENT = "conformance/attemptstore/commit_recovery_test.go"
MODEL = "conformance/attemptstore/suite_test.go"
SOURCES = [
    CLIENT, MODEL,
    "conformance/attemptstore/suite.go",
    "conformance/attemptstore/commit_recovery.go",
    "conformance/attemptstore/query_recovery.go",
    "conformance/attemptstore/query_recovery_test.go",
    "conformance/attemptstore/README.md",
    "conformance/attemptstore/doc.go",
    "internal/aprime/application/ports.go",
    "internal/aprime/application/attempts.go",
    "internal/aprime/application/queries.go",
    "internal/aprime/effect/aggregate.go",
]
LIFECYCLES = ["accepted", "completed", "rejected", "cancelled", "superseded", "unknown-state",
              "cancel-requested", "superseded-flag"]
QUERY_TOP = "TestReferenceModelSatisfiesQueryRecoveryContract"


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def patch(text, old, new, name):
    if text.count(old) != 1:
        raise SystemExit(f"anchor for {name} not unique: {text.count(old)}")
    return text.replace(old, new)


# A per-client read cache: a plausible adapter optimisation that hides later
# lifecycle and claim changes from the same client.
CACHE_FIELD = (
    "\tapp.AttemptStore\n\tfaults *recoveryFaults\n}\n",
    "\tapp.AttemptStore\n\tfaults *recoveryFaults\n\tcache  map[app.AttemptKey]app.AttemptSnapshot\n}\n",
)
CACHE_READ = (
    "\treturn s.AttemptStore.LoadAttempt(ctx, key)\n}\n",
    "\tif cached, ok := s.cache[key]; ok {\n\t\treturn cached, nil\n\t}\n"
    "\tloaded, err := s.AttemptStore.LoadAttempt(ctx, key)\n"
    "\tif err == nil {\n\t\tif s.cache == nil {\n\t\t\ts.cache = make(map[app.AttemptKey]app.AttemptSnapshot)\n\t\t}\n"
    "\t\ts.cache[key] = loaded\n\t}\n\treturn loaded, err\n}\n",
)
EXPIRED_READ = (
    "\tif record.Key != key {\n\t\treturn app.AttemptSnapshot{}, app.ErrSnapshot\n\t}\n\treturn record, nil\n",
    "\tif record.Key != key || s.expired[slot(key)] {\n\t\treturn app.AttemptSnapshot{}, app.ErrSnapshot\n\t}\n\treturn record, nil\n",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.output)
    os.makedirs(out)  # must not exist
    root = os.getcwd()
    before = {path: sha(path) for path in SOURCES}
    client = open(CLIENT).read()
    model = open(MODEL).read()
    cached = patch(patch(client, *CACHE_FIELD, "cache field"), *CACHE_READ, "cache read")
    expired = patch(model, *EXPIRED_READ, "expired read")

    query_only = ["-run", "^" + QUERY_TOP + "$"]
    all_reference = ["-run", "^TestReferenceModelSatisfies"]
    variants = {
        "q0-current": ({}, query_only, 0, None, []),
        "q1-caching-reopened-client": (
            {CLIENT: cached}, query_only, 1, "query lost stored presence/history/context",
            [f"--- FAIL: {QUERY_TOP}/closed-work/{name} " for name in LIFECYCLES]
            + [f"--- FAIL: {QUERY_TOP}/claim-change "]),
        "q2-load-refuses-expired-lease": ({MODEL: expired}, all_reference, 0, None, []),
    }
    extra_diagnostics = {"q1-caching-reopened-client": "query exposed records under a stale scoped claim key"}
    env = dict(os.environ, GOFLAGS="-buildvcs=false")
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    results = []
    for name, (files, selector, expected, diagnostic, named_fails) in variants.items():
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
        command += selector + ["./conformance/attemptstore"]
        started = time.time()
        proc = subprocess.run(command, capture_output=True, text=True, env=env)
        log = proc.stdout + proc.stderr
        with open(os.path.join(directory, "go-test.txt"), "w") as handle:
            handle.write(log)
        wanted = [d for d in (diagnostic, extra_diagnostics.get(name)) if d]
        missing = [line for line in named_fails if line not in log] + [d for d in wanted if d not in log]
        ok = (proc.returncode == expected and not missing
              and "[build failed]" not in log and "DATA RACE" not in log)
        results.append({"name": name, "command": command, "exit": proc.returncode, "expected_exit": expected,
                        "diagnostics": wanted, "missing": missing, "as_expected": ok,
                        "fail_lines": log.count("--- FAIL:"), "pass_lines": log.count("--- PASS:"),
                        "seconds": round(time.time() - started, 2)})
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
