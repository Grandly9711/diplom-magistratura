"""Claude's independent recheck probes of the Codex RP-02 fix (14.10.2026).

Read-only with respect to the reviewed sources: every variant is a Go -overlay
built from the current files; copies end in .txt so the repository gate does
not build them. Run from the repository root:

    python3 -I -B handoff/RECHECK-claude-rp02-2026-10-14-evidence/probes.py --output DIR

DIR must not exist. Unlike the Codex runner (one named subtest per mutant),
every variant here runs the whole conformance/attemptstore package (Run,
RunCommitRecovery, RunQueryRecovery) under -race, and the FAIL lines of each
killed variant must lie inside substituted-journal-at-use: the new case, not
some other case, is what detects it. Model mutants r1..g2c are reused verbatim
from my RP-01 probes.py (hash recorded in result.json).

v0   current sources. Exit 0, both substituted-journal-at-use subtests PASS.
r1   my RP-01 p1 (load without Replay). Exit 1, truncated-journal load diagnostic.
r2   my RP-01 p2 (commit without Replay). Exit 1, truncated-journal commit diagnostic.
g1   load and commit check only the journal head version, then use the
     projection. Exit 1, load diagnostic of the new case, FAILs only there.
g2   load and commit call Replay as a validator and keep the projection. Same.
g2l  g2 in LoadAttempt only. Same.
g2c  g2 in CommitAttempt only. Exit 1, "admitted work through substituted journal".
k    new class, not in either earlier runner: a per-store replay cache keyed by
     (scope/effect, committed version, journal length), used by load and
     commit. Plausible adapter optimisation; it misses a same-length rewrite.
     Exit 1, load diagnostic, FAILs only in the new case.
kl   k in LoadAttempt only. Exit 1, load diagnostic.
kc   k in CommitAttempt only. Exit 1 inside the new case. The substituted
     commit is refused (its cache miss replays the substituted journal), but
     that replay stays cached, so after the original journal is restored the
     positive control's valid commit is refused. Run 1 expected the
     "admitted work" diagnostic here; that expectation was mine and wrong.
kh, klh, kch   k, kl, kc against the HEAD suite.go (before RP-02).
     Exit 0: the gap covered this class too, and RP-01 truncation does not see it.
z    stricter adapter: load and commit refuse (zero snapshot, ErrJournal)
     whenever the replayed Effect differs from the stored projection. The
     whole package must stay green: the suite must not forbid this behaviour.
"""

import argparse
import hashlib
import json
import os
import runpy
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = "conformance/attemptstore/suite.go"
MODEL = "conformance/attemptstore/suite_test.go"
RP01_PROBES = "handoff/RECHECK-claude-rp01-2026-10-14-evidence/probes.py"
CODEX_SOURCES = "handoff/RP02-journal-value-codex-2026-10-14-evidence/sources.sha256"

PROBES = runpy.run_path(RP01_PROBES)
LOAD, COMMIT, MODELS = PROBES["LOAD"], PROBES["COMMIT"], PROBES["MODELS"]

STRUCT = "\texpired map[recordKey]bool\n}\n"
CACHE_STRUCT = ("\texpired map[recordKey]bool\n\treplays map[replayKey]effect.Effect\n}\n\n"
                "// replayKey is a probe-only cache key: same version and length means \"unchanged\".\n"
                "type replayKey struct {\n\tslot    recordKey\n\tversion int64\n\tlength  int\n}\n")


def cached(journal, fail):
    return (f"\tck := replayKey{{slot(record.Key), record.Effect.Version(), len({journal})}}\n"
            "\treplayed, hit := s.replays[ck]\n"
            "\tif !hit {\n\t\tvar err error\n"
            f"\t\tif replayed, err = effect.Replay(record.Key.Identity, {journal}, record.Effect.Version()); err != nil {{\n"
            f"\t\t\t{fail}\n\t\t}}\n"
            "\t\tif s.replays == nil {\n\t\t\ts.replays = make(map[replayKey]effect.Effect)\n\t\t}\n"
            "\t\ts.replays[ck] = replayed\n\t}\n\trecord.Effect = replayed\n")


K_LOAD = cached("s.journal[slot(key)]", "return app.AttemptSnapshot{}, err")
K_COMMIT = cached("s.journal[index]", "return err")

IMPORT = 'import (\n\t"context"\n'
IMPORT_REFLECT = 'import (\n\t"context"\n\t"reflect"\n'
STRICT_LOAD = LOAD.replace("\trecord.Effect = replayed\n",
                           "\tif !reflect.DeepEqual(replayed, record.Effect) {\n"
                           "\t\treturn app.AttemptSnapshot{}, effect.ErrJournal\n\t}\n\trecord.Effect = replayed\n")
STRICT_COMMIT = COMMIT.replace("\trecord.Effect = replayed\n",
                               "\tif !reflect.DeepEqual(replayed, record.Effect) {\n"
                               "\t\treturn effect.ErrJournal\n\t}\n\trecord.Effect = replayed\n")

EDITS = dict(MODELS)
EDITS.update({
    "k": [(STRUCT, CACHE_STRUCT), (LOAD, K_LOAD), (COMMIT, K_COMMIT)],
    "kl": [(STRUCT, CACHE_STRUCT), (LOAD, K_LOAD)],
    "kc": [(STRUCT, CACHE_STRUCT), (COMMIT, K_COMMIT)],
    "z": [(IMPORT, IMPORT_REFLECT), (LOAD, STRICT_LOAD), (COMMIT, STRICT_COMMIT)],
})

TOP = "TestReferenceModelSatisfiesAttemptStoreContract"
CASE = TOP + "/substituted-journal-at-use"
SUBTESTS = [CASE + "/cancelled-vs-dispatched", CASE + "/no-effect-vs-uncertain"]
LOAD_TRUNC = "load admitted a projection with truncated journal or exposed a result"
COMMIT_TRUNC = "store admitted work through truncated journal gate"
LOAD_SUB = "load returned projection facts absent from the valid journal"
COMMIT_SUB = "store admitted work through substituted journal gate"
STALE_RESTORE = "valid commit refused: effect: same-effect retry not allowed"

# name -> (model edits key or None, suite at HEAD?, expected exit, diagnostic, FAILs only in the new case?)
VARIANTS = [
    ("v0", None, False, 0, None, False),
    ("r1", "r1", False, 1, LOAD_TRUNC, False),
    ("r2", "r2", False, 1, COMMIT_TRUNC, False),
    ("g1", "g1", False, 1, LOAD_SUB, True),
    ("g2", "g2", False, 1, LOAD_SUB, True),
    ("g2l", "g2l", False, 1, LOAD_SUB, True),
    ("g2c", "g2c", False, 1, COMMIT_SUB, True),
    ("k", "k", False, 1, LOAD_SUB, True),
    ("kl", "kl", False, 1, LOAD_SUB, True),
    ("kc", "kc", False, 1, STALE_RESTORE, True),
    ("kh", "k", True, 0, None, False),
    ("klh", "kl", True, 0, None, False),
    ("kch", "kc", True, 0, None, False),
    ("z", "z", False, 0, None, False),
]


def sha(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def patch(text, old, new, name):
    if text.count(old) != 1:
        raise SystemExit(f"anchor for {name} not unique: {text.count(old)}")
    return text.replace(old, new)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    out = os.path.abspath(args.output)
    os.makedirs(out)
    root = os.getcwd()
    sources = [line.split("  ", 1)[1].strip() for line in open(CODEX_SOURCES) if line.strip()]
    sources += [CODEX_SOURCES, RP01_PROBES]
    before = {path: sha(path) for path in sources}
    model = open(MODEL).read()
    head_suite = subprocess.run(["git", "show", "HEAD:" + SUITE], capture_output=True, text=True, check=True).stdout
    env = dict(os.environ)
    env["PATH"] = env.get("PATH", "") + ":/usr/local/go/bin"
    env.setdefault("GOCACHE", "/tmp/diplom-go-cache")
    report = {"go": subprocess.run(["go", "version"], capture_output=True, text=True, env=env).stdout.strip(),
              "head": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
              "probes_sha256": sha(__file__), "rp01_probes_sha256": sha(RP01_PROBES),
              "head_suite_sha256": hashlib.sha256(head_suite.encode()).hexdigest(),
              "sources_before": before, "variants": []}
    for name, edits, at_head, want_exit, diagnostic, only_case in VARIANTS:
        folder = os.path.join(out, name)
        os.makedirs(folder)
        replace = {}
        if edits:
            text = model
            for old, new in EDITS[edits]:
                text = patch(text, old, new, name)
            path = os.path.join(folder, "suite_test.go.txt")
            open(path, "w").write(text)
            replace[os.path.join(root, MODEL)] = path
        if at_head:
            path = os.path.join(folder, "suite.go.txt")
            open(path, "w").write(head_suite)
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
        outside = [test for test in failed if test != TOP and test != CASE and test not in SUBTESTS]
        ok = (run.returncode == want_exit and "[build failed]" not in text
              and "WARNING: DATA RACE" not in text and (diagnostic is None or diagnostic in text)
              and abs(wall - mono) <= 60)
        if only_case:
            ok = ok and failed and not outside
        if want_exit == 0 and not at_head:
            ok = ok and all(f"--- PASS: {test} " in text for test in SUBTESTS)
        report["variants"].append({"name": name, "model": edits, "suite_at_head": at_head, "command": command,
                                   "exit": run.returncode, "expected_exit": want_exit, "diagnostic": diagnostic,
                                   "wall_seconds": round(wall, 1), "monotonic_seconds": round(mono, 1),
                                   "failed_tests": failed, "failed_outside_new_case": outside, "as_expected": bool(ok)})
        print(name, run.returncode, "ok" if ok else "UNEXPECTED", flush=True)
    after = {path: sha(path) for path in sources}
    report["sources_after"] = after
    report["accepted"] = before == after and all(v["as_expected"] for v in report["variants"])
    json.dump(report, open(os.path.join(out, "result.json"), "w"), indent=2)
    print("accepted:", report["accepted"])


if __name__ == "__main__":
    main()
