"""Manual smoke of A-15 and its mutants on the exploration stand (not acceptance evidence).
Usage (repository root): python3 -I -B smoke-a15-mutants.py SCRATCH_DIR ENDPOINT"""
import json, os, re, subprocess, sys
S, E = sys.argv[1], sys.argv[2]
src = "conformance/b08ext/admission_test.go"
text = open(src).read()
M = {
 "base": [],
 "a15-wrong-id": [("a15AuditID  = true", "a15AuditID  = false")],
 "a15-needle-marker": [("a15Needle   = false", "a15Needle   = true")],
 "a15-hook-keeps-rv": [("a13StripRV  = true", "a13StripRV  = false")],
}
env = dict(os.environ, APRIME_B08_ENDPOINT=E, APRIME_B08_DISPOSABLE="true", APRIME_B08_CONTROLLERS="true", APRIME_B08_AUDIT="true")
for name, edits in M.items():
    t = text
    for old, new in edits:
        assert t.count(old) == 1, (name, t.count(old))
        t = t.replace(old, new)
    path = os.path.join(S, name + ".go.txt")
    open(path, "w").write(t)
    overlay = os.path.join(S, name + ".json")
    json.dump({"Replace": {os.path.abspath(src): path}}, open(overlay, "w"))
    r = subprocess.run(["go", "test", "-buildvcs=false", "-tags", "b08", "-count=1", "-v", "-timeout", "10m", "-overlay", overlay,
                        "-run", "^TestAdmissionA15AuditTraces$", "./conformance/b08ext"], capture_output=True, text=True, env=env)
    out = r.stdout + r.stderr
    open(os.path.join(S, name + ".txt"), "w").write(out)
    diag = [l.strip() for l in out.splitlines() if re.search(r"NOT EXERCISED|audit trace|left an audit|annotations without|FAIL wrong|--- PASS|--- FAIL", l)]
    print(name, "exit", r.returncode, "|", " || ".join(d[:230] for d in diag[-2:]), flush=True)
