"""Does the N-5 runner reject a suite that lost the restore control? (Claude, 14.10.2026)

The Codex N-5 runner shows that kc escapes when the restore block is removed
in an overlay. This probe asks the converse: if the block were removed from
the suite itself, would the runner notice? Each variant extracts HEAD with
git archive into a fresh directory under --scratch, adds the untracked N-5
runner, edits only that copy's suite.go and runs the unmodified runner there.
The copy has no .git; the runner's `git rev-parse HEAD` reads the real
repository through GIT_DIR (run 1 failed without it). The repository is
never written. Run from the repository root:

    python3 -I -B handoff/RECHECK-claude-n05-2026-10-14-evidence/ablate.py --scratch DIR --output DIR

a0  copy unchanged. Runner exit 0, accepted: the copy reproduces the tree.
a1  whole restore block removed (the same text as restore-control.py RESTORE).
    Runner exit 1, "named semantic failure missing: commit-cache-".
a2  only the post-restore commit check removed (commitAndCheck and the
    neighbor check after it); the restored-load check stays. Exit 1, same
    message: the commit check is the part that guards kc.
"""

import argparse
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNNER = "handoff/N05-cache-control-codex-2026-10-14-evidence/run-mutants.py"
SUITE = "conformance/attemptstore/suite.go"
RESTORE = runpy.run_path("handoff/RECHECK-claude-rp02-2026-10-14-evidence/restore-control.py")["RESTORE"]
COMMIT_CHECK = ('\t\t\t\tcommitAndCheck(t, ctx, f, s, "new-attempt")\n'
                "\t\t\t\tcheckRecoveryRecords(t, ctx, f, neighbor)\n\t\t\t})\n\t\t}\n\t})\n"
                '\tt.Run("placement-at-commit", func(t *testing.T) {\n')
VARIANTS = [
    ("a0", None, None, 0, "11 violations detected"),
    ("a1", RESTORE, "", 1, "named semantic failure missing: commit-cache-"),
    ("a2", COMMIT_CHECK, "\t\t\t})\n\t\t}\n\t})\n\tt.Run(\"placement-at-commit\", func(t *testing.T) {\n", 1,
     "named semantic failure missing: commit-cache-"),
]


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scratch", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    scratch, out = os.path.abspath(args.scratch), os.path.abspath(args.output)
    os.makedirs(scratch)
    os.makedirs(out)
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    watched = [SUITE, RUNNER]
    before = {path: sha(path) for path in watched}
    report = {"head": head, "script_sha256": sha(__file__), "sources_before": before, "variants": []}
    archive = subprocess.run(["git", "archive", "HEAD"], capture_output=True, check=True).stdout
    git_dir = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, check=True).stdout.strip()
    for name, old, new, want_exit, message in VARIANTS:
        copy = os.path.join(scratch, name)
        os.makedirs(copy)
        subprocess.run(["tar", "-x", "-C", copy], input=archive, check=True)
        os.makedirs(os.path.join(copy, os.path.dirname(RUNNER)), exist_ok=True)
        shutil.copyfile(RUNNER, os.path.join(copy, RUNNER))
        suite_path = os.path.join(copy, SUITE)
        if old is not None:
            text = open(suite_path).read()
            if text.count(old) != 1:
                raise SystemExit(f"{name}: anchor occurs {text.count(old)} times")
            open(suite_path, "w").write(text.replace(old, new))
        diff = subprocess.run(["diff", "-u", SUITE, suite_path], capture_output=True, text=True).stdout
        open(os.path.join(out, name + "-suite.diff"), "w").write(diff)
        env = dict(os.environ)
        env["PATH"] = env.get("PATH", "") + ":/usr/local/go/bin"
        env["GIT_DIR"] = git_dir
        wall, mono = time.time(), time.monotonic()
        run = subprocess.run(["python3", "-I", "-B", RUNNER, "--output", os.path.join(out, name)],
                             cwd=copy, capture_output=True, text=True, env=env)
        wall, mono = time.time() - wall, time.monotonic() - mono
        text = run.stdout + run.stderr
        open(os.path.join(out, name + ".out"), "w").write(text)
        ok = run.returncode == want_exit and message in text and abs(wall - mono) <= 60
        report["variants"].append({"name": name, "exit": run.returncode, "expected_exit": want_exit,
                                   "message": message, "suite_sha256": sha(suite_path),
                                   "wall_seconds": round(wall, 1), "monotonic_seconds": round(mono, 1),
                                   "as_expected": ok})
        print(name, run.returncode, "ok" if ok else "UNEXPECTED", flush=True)
    report["sources_after"] = {path: sha(path) for path in watched}
    report["accepted"] = before == report["sources_after"] and all(v["as_expected"] for v in report["variants"])
    json.dump(report, open(os.path.join(out, "result.json"), "w"), indent=2)
    print("accepted:", report["accepted"])


if __name__ == "__main__":
    main()
