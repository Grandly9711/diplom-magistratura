#!/usr/bin/env python3
"""Offline mutants of isEtcdTimeout: each weakens one condition through
`go test -overlay`; TestEtcdTimeoutPredicate must fail on every one.
Usage from the repository root:
    python3 -I handoff/B08-ambiguity-evidence-claude-2026-10-08/predicate-mutants.py
"""
import hashlib, json, pathlib, subprocess, sys, tempfile

root = pathlib.Path(__file__).resolve().parents[2]
src = root / "conformance/b08ext/ambiguity_test.go"
orig = src.read_text()
M = {
    "p1-no-body-code": ('\tif code, ok := o["code"].(json.Number); !ok || code.String() != "500" {\n\t\treturn false\n\t}\n', '\t_ = json.Number("")\n'),
    "p2-any-reason": ('\treturn !present || reason == ""\n', '\t_, _ = reason, present\n\treturn true\n'),
    "p3-substring-message": ('o["message"] != etcdRequestTimeout {', '!strings.Contains(fmt.Sprint(o["message"]), etcdRequestTimeout) {'),
    "p4-no-apiversion": (' || o["apiVersion"] != "v1"', ''),
    "p5-no-status": ('\t\to["status"] != "Failure" || ', '\t\t'),
    "p6-no-http-code": ('r.code != http.StatusInternalServerError || ', ''),
    "p7-statusReason": ('\treason, present := o["reason"]\n\treturn !present || reason == ""\n', '\treason, _ := statusReason(o)\n\treturn reason == ""\n'),
    "p8-no-kind": (' || o["kind"] != "Status"', ''),
}
print("ambiguity_test.go sha256", hashlib.sha256(orig.encode()).hexdigest())
ok = True
with tempfile.TemporaryDirectory() as tmp:
    for name, (old, new) in M.items():
        if orig.count(old) != 1:
            sys.exit(f"{name}: pattern occurs {orig.count(old)} times")
        f = pathlib.Path(tmp) / (name + ".go")
        f.write_text(orig.replace(old, new))
        ov = pathlib.Path(tmp) / (name + ".json")
        ov.write_text(json.dumps({"Replace": {str(src): str(f)}}))
        p = subprocess.run(["go", "test", "-buildvcs=false", "-tags", "b08", "-count=1", "-overlay", str(ov),
                            "-run", "^TestEtcdTimeoutPredicate$", "./conformance/b08ext"],
                           cwd=root, capture_output=True, text=True)
        out = p.stdout + p.stderr
        built = "build failed" not in out and "setup failed" not in out
        caught = [l.strip() for l in out.splitlines() if "accepted=" in l]
        killed = p.returncode == 1 and built and bool(caught)
        ok &= killed
        print(f"{name}: exit {p.returncode} built={built} killed={killed}")
        for line in caught:
            print("   ", line)
print("baseline:", subprocess.run(["go", "test", "-buildvcs=false", "-tags", "b08", "-count=1", "-run",
                                   "^TestEtcdTimeoutPredicate$", "./conformance/b08ext"], cwd=root,
                                  capture_output=True, text=True).stdout.strip())
print("source unchanged", hashlib.sha256(src.read_bytes()).hexdigest() == hashlib.sha256(orig.encode()).hexdigest())
sys.exit(0 if ok else 1)
