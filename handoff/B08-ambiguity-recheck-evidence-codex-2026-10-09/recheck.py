#!/usr/bin/env python3
"""Offline independent B08 revision-2 recheck; peer sources remain untouched.

Reuse the first review's recorded counterexample through Go overlay, exercise
the direct concurrent-Update scope comparison, and repeat peer oracle mutants.
Live acceptance here is an audit of saved peer runs, not a new cluster run.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

evidence = Path(__file__).resolve().parent
root = evidence.parents[1]
peer = root / "handoff/B08-ambiguity-evidence-claude-2026-10-09"
old_review = root / "handoff/B08-written-diff-review-evidence-codex-2026-10-09"
controllers = root / "conformance/b08ext/controllers_test.go"
ambiguity = root / "conformance/b08ext/ambiguity_test.go"
source_paths = sorted(root.glob("conformance/b08ext/*.go")) + [root / "scripts/b08-kind-stand.sh", root / "scripts/b08-disposable-stand.sh"]


def hashes():
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths}


def command(name, argv, expected=0, diagnostic=None):
    env = dict(os.environ, GOCACHE="/tmp/diplom-go-cache", APRIME_B08_ENDPOINT="", APRIME_B08_CONTROLLERS="")
    p = subprocess.run(argv, cwd=root, env=env, text=True, capture_output=True, timeout=180)
    out = p.stdout + p.stderr
    (evidence / (name + ".txt")).write_text(out)
    checked = p.returncode == expected and (diagnostic is None or diagnostic in out)
    print(name, "exit", p.returncode, "expectation_met", checked, flush=True)
    return {"name": name, "command": argv, "exit": p.returncode, "expected_exit": expected,
            "diagnostic": diagnostic, "expectation_met": checked, "log": name + ".txt"}


def audit(before):
    results = {}
    for stand in ("kind", "bare"):
        d = json.loads((peer / stand / "result.json").read_text())
        log = (peer / stand / "baseline.txt").read_text()
        top = re.findall(r"^--- PASS: (\S+)", log, re.M)
        sub = re.findall(r"^    --- PASS: (\S+)", log, re.M)
        skip = re.findall(r"^--- SKIP: (\S+)", log, re.M)
        assert len(top) + len(sub) == d["baseline"]["pass"]
        assert len(skip) == d["baseline"]["skip"]
        assert d["baseline"]["fail"] == 0 and "--- FAIL:" not in log
        assert d["source_hashes_before"] == d["source_hashes_after"] == before
        assert d["baseline"]["exit"] == d["stand_down"]["exit"] == 0
        assert d["sources_unchanged"] and d["state_dir_removed"] and not d["host_suspended"]
        memory = [line.split("\t") for line in (peer / stand / "memory.tsv").read_text().splitlines()[1:]]
        assert {"MemAvailable": min(int(s[2]) for s in memory), "SwapFree": min(int(s[3]) for s in memory)} == d["memory_kB_min"]
        runner = root / "handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py"
        assert d["runner_sha256"] == hashlib.sha256(runner.read_bytes()).hexdigest()
        mutants = []
        for m in d.get("mutants", []):
            out = (peer / stand / m["log"]).read_text()
            assert m["exit"] == 1 and m["built"] and m["killed_for_expected_reason"]
            assert "[build failed]" not in out and re.search(m["diagnostic"], out)
            mutants.append({"name": m["name"], "exit": m["exit"],
                            "diagnostics": [l.strip() for l in out.splitlines() if re.search(m["diagnostic"], l)]})
        results[stand] = {"top_pass": top, "sub_pass": sub, "skip": skip,
                          "baseline_command": d["baseline"]["command"], "rounds": d["rounds"],
                          "summary": d["baseline"]["summary"], "mutants": mutants,
                          "memory_kB_min": d["memory_kB_min"], "source_hashes_match": True,
                          "cleanup_passed": True, "host_suspended": False}
    adir = peer / "admission-recheck"
    admission = json.loads((adir / "recheck.json").read_text())
    live = json.loads((adir / "live/run.json").read_text())
    for record in (admission, live):
        assert record["source_before"] == record["source_after"]
        assert all(hashlib.sha256((root / p).read_bytes()).hexdigest() == h for p, h in record["source_after"].items())
        assert record["source_unchanged"]
    assert admission["accepted_checks"] and admission["cleanup_passed"] and all(admission["checks"].values())
    exits = {r["name"]: r["exit"] for r in live["results"]}
    assert exits["baseline"] == 0
    baseline = (adir / "live/baseline.txt").read_text()
    assert len(re.findall(r"^--- PASS: TestAdmission", baseline, re.M)) == 6
    assert exits["a09-malformed-kind"] == exits["a01-retained-replicas"] == 1
    assert 'reason="BadRequest"' in (adir / "live/a09-malformed-kind.txt").read_text()
    assert "FAIL wrong reason" in (adir / "live/a09-malformed-kind.txt").read_text()
    assert "K13 migration left replicas ownership with the executor" in (adir / "live/a01-retained-replicas.txt").read_text()
    admission_diagnostics = {
        "author-a01-selector": "NOT EXERCISED", "author-a02-warn": "G-ADM 1 violated",
        "author-a03-ignore": "G-ADM 1 violated", "author-a06-image-only": "NOT REFUTED",
        "author-a09-no-preconditions": "G-ADM 3 violated", "author-a11-warn": "G-ADM 1 violated",
    }
    for mutant in live["author_mutants"]:
        out = (adir / "live" / (mutant["name"] + ".txt")).read_text()
        assert mutant["killed_for_expected_reason"] and exits[mutant["name"]] == 1
        assert "--- FAIL: TestAdmission" in out and "[build failed]" not in out
        assert admission_diagnostics[mutant["name"]] in out
    results["admission"] = {"accepted_checks": True, "cleanup_passed": True, "exits": exits,
                            "author_six": live["author_mutants"], "current_hashes_match": True}
    source_manifest = dict((p, h) for h, p in (line.split() for line in (peer / "source.sha256").read_text().splitlines()))
    assert all(before[p] == h for p, h in source_manifest.items())
    oracle = (root / "conformance/b08ext/controller_oracle_test.go").read_text()
    for const, file in (("recordedA01Create", "recorded-create.json"), ("recordedA01Settled", "recorded-settled.json")):
        raw = re.search(r"const " + const + r" = `(.*?)`", oracle, re.S).group(1)
        assert raw == (old_review / file).read_text().rstrip("\n")
    results["peer_fixtures_identical_to_first_review"] = True
    gate = (peer / "gate.txt").read_text()
    results["gate_command_exits"] = re.findall(r"^\$ ([^\n]+)\n[\s\S]*?^exit=(\d+)$", gate, re.M)
    failed_packages = re.findall(r"^FAIL\t(\S+)", gate, re.M)
    assert failed_packages == ["pipeline-tool/internal/aprime/application"] * 2
    results["peer_gate_failure_packages"] = failed_packages
    (evidence / "peer-evidence-audit.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")
    print("peer evidence audit passed", flush=True)


def main():
    before = hashes()
    audit(before)
    tests = (old_review / "review-tests.go.txt").read_text()
    for const, file in (("reviewRecordedCreate", "recorded-create.json"), ("reviewRecordedSettled", "recorded-settled.json")):
        tests += "\nconst " + const + " = " + json.dumps((old_review / file).read_text().rstrip("\n")) + "\n"
    tests += '''
// TestReviewConcurrentUpdateScope repeats the independent scope expression
// used before writtenDiff in TestConcurrentK13Update on recorded snapshots.
func TestReviewConcurrentUpdateScope(t *testing.T) {
    t.Setenv("APRIME_B08_CONTROLLERS", "true")
    observed := reviewWrittenFixture(t, reviewRecordedCreate)
    final := expectedAfterUpdate(t, reviewWrittenFixture(t, reviewRecordedSettled), image("b"))
    expected := expectedAfterUpdate(t, observed, image("b"))
    if !reflect.DeepEqual(controllerScope(t, expected), controllerScope(t, final)) {
        t.Fatal("direct concurrent Update scope still rejects controller-only revision")
    }
}
'''
    (evidence / "review-tests.go.txt").write_text(tests)
    original = controllers.read_text()
    checks = []
    go_test = ["go", "test", "-buildvcs=false", "-race", "-tags", "b08", "-count=1", "-v"]
    with tempfile.TemporaryDirectory(prefix="aprime-b08-r2-review-") as tmp:
        tmp = Path(tmp)

        def overlay(name, mapping):
            replace = {}
            for i, (src, body) in enumerate(mapping.items()):
                p = tmp / (name + str(i) + ".go")
                p.write_text(body)
                replace[str(src)] = str(p)
            ov = tmp / (name + ".json")
            ov.write_text(json.dumps({"Replace": replace}))
            return ov

        current = overlay("current", {controllers: original + "\n" + tests})
        checks.append(command("original-counterexample-now-green", go_test + ["-overlay", str(current), "-run", "^TestReview", "./conformance/b08ext"]))
        block = '\t\tif len(annotations) == 0 {\n\t\t\tp["annotations"] = nil\n\t\t}\n'
        assert original.count(block) == 1
        partial = original.replace(block, "")
        old = '\tw, a := controllerScope(t, written), controllerScope(t, after)\n'
        local_fix = old + ('\tfor _, projected := range []map[string]any{w, a} {\n'
                           '\t\tif annotations, ok := projected["annotations"].(map[string]any); ok && len(annotations) == 0 {\n'
                           '\t\t\tprojected["annotations"] = nil\n\t\t}\n\t}\n')
        assert partial.count(old) == 1
        partial = partial.replace(old, local_fix)
        proposed = overlay("prior-local-fix", {controllers: partial + "\n" + tests})
        checks.append(command("prior-local-fix-is-insufficient", go_test + ["-overlay", str(proposed), "-run", "^TestReview", "./conformance/b08ext"],
                              1, "direct concurrent Update scope still rejects controller-only revision"))
        blank = "//go:build b08\n\npackage b08ext_test\n"
        no_ambiguity = overlay("without-ambiguity", {ambiguity: blank})
        checks.append(command("without-ambiguity", go_test + ["-overlay", str(no_ambiguity), "./conformance/b08ext"]))
        checks.append(command("vet-without-ambiguity", ["go", "vet", "-buildvcs=false", "-tags", "b08", "-overlay", str(no_ambiguity), "./conformance/b08ext"]))
    checks.append(command("offline-package", go_test + ["./conformance/b08ext"]))
    checks.append(command("oracle-mutants", ["python3", "-I", str(peer / "oracle-mutants.py")]))
    checks.append(command("predicate-mutants", ["python3", "-I", str(root / "handoff/B08-ambiguity-evidence-claude-2026-10-08/predicate-mutants.py")]))
    logs = root / "handoff/B08-ambiguity-evidence-claude-2026-10-08"
    checks.append(command("replan-depth", ["python3", "-I", str(peer / "replan-depth.py"),
                                          str(logs / "kind-run2-unattributed/baseline.txt"),
                                          str(logs / "kind-run4-limit3/baseline.txt"), str(logs / "kind/baseline.txt")]))
    checks.append(command("vet", ["go", "vet", "-buildvcs=false", "-tags", "b08", "./conformance/b08ext"]))
    result = {"head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
              "go_version": subprocess.check_output(["go", "version"], text=True).strip(), "checks": checks,
              "source_hashes_before": before, "source_hashes_after": hashes()}
    result["sources_unchanged"] = result["source_hashes_before"] == result["source_hashes_after"]
    (evidence / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    assert result["sources_unchanged"] and all(c["expectation_met"] for c in checks)


if __name__ == "__main__":
    main()
