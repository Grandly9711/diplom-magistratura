#!/usr/bin/env python3
"""Independently review admission slice 2 on an owned disposable kind stand.

Peer source files stay unchanged: mutants and transport fault fixtures use Go
overlays. A synthetic short-deadline reply deliberately suppresses request I/O;
its PASS reproduces a missing call oracle, not a Kubernetes server defect.
Only the new four tests run as the live race baseline. Cleanup is attempted in
finally; credentials remain in the temporary stand, never in review evidence.
"""

import argparse
import datetime
import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py"
spec = importlib.util.spec_from_file_location("review_step_runner", BASE)
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
SOURCE = "conformance/b08ext/admission_test.go"
API = "conformance/b08ext/api_test.go"
PKG = "./conformance/b08ext"
TESTS = ["TestAdmissionA04WebhookTimeout", "TestAdmissionA05IgnoredWebhookUnderDeny",
         "TestAdmissionA08ProfileDriftBetweenSnapshots", "TestAdmissionA10MutatingMigration"]

MUTANTS = [
    ("author-a04-unknown", SOURCE, "a04Unknown  = true", "a04Unknown  = false", TESTS[0],
     'classified "refused", i.e. as no write'),
    ("author-a05-no-vap", SOURCE, "a05ViaVAP   = true", "a05ViaVAP   = false", TESTS[1],
     "G-ADM 1 violated"),
    ("author-a08-trust-digest", SOURCE, "a08Trust    = false", "a08Trust    = true", TESTS[2],
     "ADM-04 boundary ignored"),
    ("author-a10-apply-only", SOURCE, "a10Full     = true", "a10Full     = false", TESTS[3],
     "NOT REFUTED"),
    ("a10-remove-shared-scope-check", SOURCE,
     'if !reflect.DeepEqual(scope(t, before), scope(t, after)) {\n\t\treturn errors.New("K13 migration changed UID, spec or protected metadata")',
     'if false {\n\t\treturn errors.New("K13 migration changed UID, spec or protected metadata")',
     TESTS[3], "NOT REFUTED"),
    ("a08-remove-stable-profile", SOURCE,
     '\tstable := "aprime-a08s-" + suffix(t)\n'
     '\tapi.admit(t, "validatingadmissionpolicies", validatingPolicy(stable, drift, "true", "aprime A-08 stable profile", "UPDATE"))\n'
     '\tapi.admit(t, "validatingadmissionpolicybindings", validatingBinding(stable, drift, "Warn"))\n',
     "", TESTS[2], "INCONCLUSIVE: the admission inventory is empty"),
]

FAULT_ANCHOR = "func (api *probeAPI) send(method, path, contentType string, body any) (response, error) {"
FAULT_REPLY = FAULT_ANCHOR + '''
	if strings.Contains(path, "&timeout=200ms") {
		fmt.Println("REVIEW: synthetic short-deadline 504; request deliberately not sent")
		return decodeResponse(http.StatusGatewayTimeout, []byte(`{"metadata":{},"status":"Failure","message":"Timeout: request did not complete within the allotted timeout","reason":"Timeout","details":{},"code":504}`))
	}'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    go = shutil.which("go")
    if not go:
        raise RuntimeError("go is unavailable")
    state = Path(tempfile.mkdtemp(prefix="aprime-codex-admission2-"))
    stand = state / "stand"
    helper = ROOT / "scripts/b08-kind-stand.sh"
    env = dict(os.environ, B08_STAND_DIR=str(stand), B08_BIN_DIR="/home/user/.local/aprime-b08-bin",
               B08_PROXY_PORT="18022", APRIME_B08_ENDPOINT="http://127.0.0.1:18022",
               APRIME_B08_DISPOSABLE="true", APRIME_B08_CONTROLLERS="true", GOCACHE="/tmp/diplom-go-cache")
    before = base.hashes(ROOT)
    report = {"head": base.subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "go_version": base.subprocess.check_output([go, "version"], text=True).strip(),
              "stand": str(stand), "source_before": before, "steps": [], "mutants": [],
              "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "base_runner_sha256": hashlib.sha256(BASE.read_bytes()).hexdigest()}
    (out / "sources.sha256").write_text("".join(f"{h}  {p}\n" for p, h in before.items()))
    (out / "reviewed.diff").write_text(base.subprocess.check_output(
        ["git", "diff", "--", SOURCE], cwd=ROOT, text=True))
    stop_sampler = threading.Event()
    sampler = threading.Thread(target=base.sample_memory, args=(out / "memory.tsv", stop_sampler), daemon=True)
    sampler.start()
    wall, mono = time.time(), time.monotonic()

    def run(name, command, timeout):
        print("start: " + name, flush=True)
        record, text = base.run(command, ROOT, env, out / (name + ".txt"), timeout)
        record["name"] = name
        report["steps"].append(record)
        print(name + ": exit " + str(record["exit"]), flush=True)
        return record, text

    def overlay_run(name, source, needle, replacement, test):
        original = (ROOT / source).read_text()
        if original.count(needle) != 1:
            raise RuntimeError("non-unique overlay anchor: " + name)
        changed = original.replace(needle, replacement, 1)
        (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
            original.splitlines(True), changed.splitlines(True), fromfile=source, tofile=source + " (overlay)")))
        with tempfile.TemporaryDirectory(prefix="aprime-admission2-review-overlay-") as temporary:
            folder = Path(temporary)
            altered = folder / Path(source).name
            altered.write_text(changed)
            overlay = folder / "overlay.json"
            overlay.write_text(json.dumps({"Replace": {str(ROOT / source): str(altered)}}))
            return run(name, [go, "test", "-buildvcs=false", "-race", "-tags", "b08", "-count=1", "-v",
                              "-timeout=10m", "-overlay=" + str(overlay), "-run=^" + test + "$", PKG], 620)

    completed = False
    try:
        # Compile admission with ambiguity removed, repeating the AL-03 boundary.
        record, text = overlay_run("without-ambiguity", "conformance/b08ext/ambiguity_test.go",
                                  (ROOT / "conformance/b08ext/ambiguity_test.go").read_text(),
                                  "//go:build b08\n\npackage b08ext_test\n", "TestPreconditionRefusalPredicate")
        if record["exit"] != 0:
            raise RuntimeError("offline/no-ambiguity check failed")
        record, _ = run("stand-up", ["bash", str(helper), "up"], 420)
        if record["exit"] != 0:
            raise RuntimeError("stand creation failed")
        shutil.copyfile(stand / "manifest.txt", out / "stand-manifest.txt")
        record, text = run("baseline-new-race", [go, "test", "-buildvcs=false", "-race", "-tags", "b08",
                           "-count=1", "-v", "-timeout=10m", "-run=^TestAdmission(A04|A05|A08|A10)", PKG], 620)
        if record["exit"] != 0 or any("--- PASS: " + test + " " not in text for test in TESTS):
            raise RuntimeError("new-test baseline failed or skipped")
        for name, source, needle, replacement, test, diagnostic in MUTANTS:
            record, text = overlay_run(name, source, needle, replacement, test)
            killed = (record["exit"] == 1 and not record["timed_out"] and not record["suspended"]
                      and "[build failed]" not in text and "[setup failed]" not in text
                      and "WARNING: DATA RACE" not in text and "--- FAIL: " + test + " " in text
                      and diagnostic in text)
            report["mutants"].append({"name": name, "test": test, "diagnostic": diagnostic,
                                       "killed_for_expected_reason": killed})
            if not killed:
                raise RuntimeError("mutant failed for another reason or survived: " + name)
        record, text = overlay_run("a04-suppress-short-request-io", API, FAULT_ANCHOR, FAULT_REPLY, TESTS[0])
        report["a04_call_oracle_gap_reproduced"] = (record["exit"] == 0 and
            text.count("REVIEW: synthetic short-deadline 504; request deliberately not sent") == 5 and
            "--- PASS: " + TESTS[0] + " " in text)
        if not report["a04_call_oracle_gap_reproduced"]:
            raise RuntimeError("A-04 call-oracle counterexample was not reproduced")
        completed = True
    except Exception as error:
        report["error"] = str(error)
        print("review error: " + str(error), flush=True)
    finally:
        if stand.exists() and (stand / ".b08-kind-stand").exists():
            try:
                record, _ = run("stand-down", ["bash", str(helper), "down", "--purge"], 180)
                report["cleanup_passed"] = record["exit"] == 0 and not stand.exists()
            except Exception as error:
                report["cleanup_error"] = str(error)
                report["cleanup_passed"] = False
        else:
            report["cleanup_passed"] = not stand.exists()
        if report["cleanup_passed"]:
            state.rmdir()
        stop_sampler.set()
        sampler.join()
        report["source_after"] = base.hashes(ROOT)
        report["source_unchanged"] = before == report["source_after"]
        report["host_suspended"] = time.time() - wall - (time.monotonic() - mono) > base.SUSPEND_GAP or any(
            step["suspended"] for step in report["steps"])
        report["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        report["review_checks_completed"] = completed and report["cleanup_passed"] and report["source_unchanged"] and not report["host_suspended"]
        (out / "review.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({k: report.get(k) for k in ["review_checks_completed", "a04_call_oracle_gap_reproduced",
                                                   "cleanup_passed", "source_unchanged", "host_suspended"]}), flush=True)
    raise SystemExit(0 if report["review_checks_completed"] else 1)


if __name__ == "__main__":
    main()
