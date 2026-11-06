#!/usr/bin/env python3
"""Offline mutants of the controller-tolerant oracles (review WD-01).

Each mutant changes one condition of writtenDiff or controllerScope through
`go test -overlay`; the offline tests TestWrittenDiffOracle and
TestControllerScopeRevision must fail on the named subtest. o0 restores the
pre-fix controllerScope, so it also shows the new regression test red on the
code Codex reviewed. Sources are hashed before and after; nothing is rewritten.
Usage from the repository root:
    python3 -I handoff/B08-ambiguity-evidence-claude-2026-10-09/oracle-mutants.py
"""
import hashlib, json, pathlib, subprocess, sys, tempfile

root = pathlib.Path(__file__).resolve().parents[2]
pkg = root / "conformance/b08ext"
files = {name: pkg / name for name in ("ambiguity_test.go", "controllers_test.go", "controller_oracle_test.go")}
orig = {name: path.read_text() for name, path in files.items()}
TESTS = "^(TestWrittenDiffOracle|TestControllerScopeRevision)$"
SCOPE_FIXED = (
    '\tp := scope(t, copyObject(t, object))\n'
    '\tif os.Getenv("APRIME_B08_CONTROLLERS") != "true" {\n\t\treturn p\n\t}\n'
    '\tif annotations, ok := p["annotations"].(map[string]any); ok {\n'
    '\t\tdelete(annotations, "deployment.kubernetes.io/revision")\n'
    '\t\tif len(annotations) == 0 {\n\t\t\tp["annotations"] = nil\n\t\t}\n\t}\n')
SCOPE_PRE_FIX = (
    '\tp := scope(t, copyObject(t, object))\n'
    '\t_ = os.Getenv\n'
    '\tif annotations, ok := p["annotations"].(map[string]any); ok {\n'
    '\t\tdelete(annotations, "deployment.kubernetes.io/revision")\n\t}\n')
# name: (file, old, new, subtests that must fail)
M = {
    "o0-pre-fix-controllerScope": ("controllers_test.go", SCOPE_FIXED, SCOPE_PRE_FIX,
        ["TestWrittenDiffOracle/kind_recorded_Create_then_controller_revision_and_status_(WD-01)",
         "TestControllerScopeRevision/controllers=true"]),
    "o1-no-empty-normalization": ("controllers_test.go",
        '\t\tif len(annotations) == 0 {\n\t\t\tp["annotations"] = nil\n\t\t}\n', '',
        ["TestWrittenDiffOracle/kind_recorded_Create_then_controller_revision_and_status_(WD-01)",
         "TestWrittenDiffOracle/kind_revision_only_on_the_written_side"]),
    "o2-no-foreign-check": ("controllers_test.go", " && len(foreign) == 0 {", " {",
        ["TestWrittenDiffOracle/kind_foreign_status_entry_with_unchanged_scope"]),
    "o3-no-own-entry-check": ("controllers_test.go", " && reflect.DeepEqual(was, own) &&", " &&",
        ["TestWrittenDiffOracle/kind_own_entry_changed"]),
    "o4-bare-uses-controller-branch": ("controllers_test.go",
        '\tif os.Getenv("APRIME_B08_CONTROLLERS") != "true" {\n\t\tw, a := protected(t, written), protected(t, after)\n',
        '\tif false {\n\t\tw, a := protected(t, written), protected(t, after)\n',
        ["TestWrittenDiffOracle/bare_resourceVersion_only"]),
    "o5-scope-not-gated": ("controllers_test.go",
        '\tif os.Getenv("APRIME_B08_CONTROLLERS") != "true" {\n\t\treturn p\n\t}\n', '\t_ = os.Getenv\n',
        ["TestControllerScopeRevision/controllers=false"]),
}


def digest():
    return {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}


before = digest()
for name, h in before.items():
    print(f"{name} sha256 {h}")


def go_test(overlay=None):
    cmd = ["go", "test", "-buildvcs=false", "-race", "-tags", "b08", "-count=1", "-v", "-run", TESTS]
    if overlay:
        cmd += ["-overlay", str(overlay)]
    p = subprocess.run(cmd + ["./conformance/b08ext"], cwd=root, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


code, out = go_test()
base_ok = code == 0 and "--- FAIL" not in out
print(f"baseline: exit {code} pass={out.count('--- PASS: ')} fail={out.count('--- FAIL: ')}")
ok = base_ok
with tempfile.TemporaryDirectory() as tmp:
    for name, (fname, old, new, expect) in M.items():
        if orig[fname].count(old) != 1:
            sys.exit(f"{name}: pattern occurs {orig[fname].count(old)} times in {fname}")
        f = pathlib.Path(tmp) / (name + ".go")
        f.write_text(orig[fname].replace(old, new))
        ov = pathlib.Path(tmp) / (name + ".json")
        ov.write_text(json.dumps({"Replace": {str(files[fname]): str(f)}}))
        code, out = go_test(ov)
        built = "build failed" not in out and "setup failed" not in out
        failed = sorted({l.strip().split()[2] for l in out.splitlines() if l.strip().startswith("--- FAIL: ")})
        killed = code == 1 and built and all(e in failed for e in expect)
        ok &= killed
        print(f"{name}: {fname} exit {code} built={built} killed={killed}")
        print(f"    expected failing: {expect}")
        print(f"    failed: {failed}")
after = digest()
print("sources unchanged", before == after)
ok &= before == after
print(f"exit={0 if ok else 1}")
sys.exit(0 if ok else 1)
