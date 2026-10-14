"""Manual smoke of the A-14 mutants on the exploration stand (not acceptance evidence).
Usage (repository root): python3 -I -B smoke-a14-mutants.py SCRATCH_DIR"""
import json, os, re, subprocess, sys
S = sys.argv[1]
src = "conformance/b08ext/admission_test.go"
text = open(src).read()
PRED = '\treturn fmt.Errorf("not the %s precondition refusal: %s causes=%v", variant, describe(r), causes)\n'
M = {
 "a14-not-reinvoked": [("a14Reinvoke = true", "a14Reinvoke = false")],
 "a14-keeps-rv": [("a14StripRV  = true", "a14StripRV  = false")],
 "a14-unsafe-guarded": [("a14GuardAll = false", "a14GuardAll = true")],
 "a14-predicate-accepts-anything": [(PRED, "\treturn nil\n")],
 "neg-a14-no-marker": [("a14Marks    = true", "a14Marks    = false")],
}
env = dict(os.environ, APRIME_B08_ENDPOINT="http://127.0.0.1:18008", APRIME_B08_DISPOSABLE="true", APRIME_B08_CONTROLLERS="true")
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
                        "-run", "^TestAdmissionA14MutatorChainReinvocation$", "./conformance/b08ext"], capture_output=True, text=True, env=env)
    out = r.stdout + r.stderr
    diag = [l.strip() for l in out.splitlines() if re.search(r"NOT REFUTED|NOT EXERCISED|G-ADM|FAIL wrong|accepted as|did not see|written although|real calls", l)]
    print(name, "exit", r.returncode, "|", diag[-1][:230] if diag else out[-300:], flush=True)
