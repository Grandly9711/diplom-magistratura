#!/usr/bin/env python3
"""Read-only B08 review: recorded controller transition and deterministic controls.

Run from any directory with python3 -I <this script>. Tests and a proposed
normalization are injected with go test -overlay; peer files stay unchanged.
The proposed fix is a review experiment, not an implemented owner change.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

evidence = Path(__file__).resolve().parent
root = evidence.parents[1]
peer_evidence = root / "handoff/B08-ambiguity-evidence-claude-2026-10-08"
controllers = root / "conformance/b08ext/controllers_test.go"
source_paths = sorted(root.glob("conformance/b08ext/*.go")) + [root / "scripts/b08-kind-stand.sh", root / "scripts/b08-disposable-stand.sh"]


def hashes():
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths}


def run(name, args, overlay=None, expected=0, diagnostic=None):
    command = ["go", "test", "-buildvcs=false", "-race", "-tags", "b08", "-count=1", "-v"]
    if overlay:
        command += ["-overlay", str(overlay)]
    command += args + ["./conformance/b08ext"]
    env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache", APRIME_B08_ENDPOINT="", APRIME_B08_CONTROLLERS="")
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=120)
    log = result.stdout + result.stderr
    (evidence / (name + ".txt")).write_text(log)
    checked = result.returncode == expected and (diagnostic is None or diagnostic in log)
    entry = {"name": name, "command": command, "exit": result.returncode, "expected_exit": expected,
             "diagnostic": diagnostic, "expectation_met": checked, "log": name + ".txt"}
    print(name, "exit", result.returncode, "expectation_met", checked)
    return entry


def main():
    before = hashes()
    kind_result = json.loads((peer_evidence / "kind/result.json").read_text())
    bare_result = json.loads((peer_evidence / "bare/result.json").read_text())
    kind_log = (peer_evidence / "kind/baseline.txt").read_text()
    create = next(line[line.index("{"):] for line in kind_log.splitlines()
                  if "RAW A-01 Create in " in line and "answer HTTP 201" in line)
    settled = next(line[line.index("{"):] for line in kind_log.splitlines()
                   if "RAW A-01 snapshot before migration" in line)
    (evidence / "recorded-create.json").write_text(create + "\n")
    (evidence / "recorded-settled.json").write_text(settled + "\n")
    tests = (evidence / "review-tests.go.txt").read_text()
    tests += "\nconst reviewRecordedCreate = " + json.dumps(create) + "\n"
    tests += "\nconst reviewRecordedSettled = " + json.dumps(settled) + "\n"
    proposed_old = '\tw, a := controllerScope(t, written), controllerScope(t, after)\n'
    proposed_new = proposed_old + ('\tfor _, projected := range []map[string]any{w, a} {\n'
                                  '\t\tif annotations, ok := projected["annotations"].(map[string]any); ok && len(annotations) == 0 {\n'
                                  '\t\t\tprojected["annotations"] = nil\n'
                                  '\t\t}\n\t}\n')
    foreign_old = "&& len(foreign) == 0"
    original_controllers = controllers.read_text()
    assert original_controllers.count(proposed_old) == 1
    assert original_controllers.count(foreign_old) == 1
    checks = []
    with tempfile.TemporaryDirectory(prefix="aprime-written-diff-review-") as tmp:
        tmp = Path(tmp)

        def overlay(name, source, fix=False):
            if fix:
                source = source.replace(proposed_old, proposed_new)
            testfile = tmp / (name + ".go")
            testfile.write_text(source + "\n" + tests)
            replace = {str(controllers): str(testfile)}
            path = tmp / (name + ".json")
            path.write_text(json.dumps({"Replace": replace}))
            return path

        baseline = overlay("original", original_controllers)
        checks.append(run("recorded-transition-red", ["-run", "^TestReviewWrittenDiffRecordedControllerRevision$"], baseline, 1,
                          "controller-only revision addition rejected"))
        checks.append(run("controls", ["-run", "^TestReviewWrittenDiffControls$"], baseline))
        checks.append(run("foreign-manager-mutant", ["-run", "^TestReviewWrittenDiffControls$/kind_foreign_status_manager$"],
                          overlay("foreign-mutant", original_controllers.replace(foreign_old, "")), 1,
                          "diff present=false, want true"))
        checks.append(run("proposed-normalization", ["-run", "^TestReviewWrittenDiff"],
                          overlay("proposed-fix", original_controllers, fix=True)))
        checks.append(run("offline-package", []))
    result = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
              "go_version": subprocess.check_output(["go", "version"], text=True).strip(),
              "source_hashes_before": before, "source_hashes_after": hashes(),
              "current_matches_kind10": before == kind_result["source_hashes_after"],
              "kind10_matches_bare": kind_result["source_hashes_after"] == bare_result["source_hashes_after"],
              "checks": checks}
    result["sources_unchanged"] = result["source_hashes_before"] == result["source_hashes_after"]
    (evidence / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    assert result["sources_unchanged"] and result["current_matches_kind10"] and result["kind10_matches_bare"]
    assert all(c["expectation_met"] for c in checks)


if __name__ == "__main__":
    main()
