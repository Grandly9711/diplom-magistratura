#!/usr/bin/env python3
"""Recheck AD2-01/02 with the original counterexamples on an owned kind stand.

Peer sources remain unchanged. Only Go overlays inject faults or mutants;
credentials stay in the temporary stand. Recorded semantic failures, complete
positive baselines, source identity and successful cleanup are all required.
The old review modules are imported for their exact original fixture bytes.
"""

import argparse
import ast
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
PREVIOUS = ROOT / "handoff/REVIEW-codex-b08-admission2-2026-10-09-evidence"


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


review = module("previous_admission2_review", PREVIOUS / "run-review.py")
inventory = module("previous_inventory_fixture", PREVIOUS / "run-inventory-counterexample.py")
base = review.base


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    out = parser.parse_args().output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    go = shutil.which("go")
    if not go:
        raise RuntimeError("Go unavailable")
    state = Path(tempfile.mkdtemp(prefix="aprime-codex-admission2-ad2-recheck-"))
    stand = state / "stand"
    helper = ROOT / "scripts/b08-kind-stand.sh"
    env = dict(os.environ, B08_STAND_DIR=str(stand), B08_BIN_DIR="/home/user/.local/aprime-b08-bin",
               B08_PROXY_PORT="18022", APRIME_B08_ENDPOINT="http://127.0.0.1:18022",
               APRIME_B08_DISPOSABLE="true", APRIME_B08_CONTROLLERS="true", GOCACHE="/tmp/diplom-go-cache")
    before = base.hashes(ROOT)
    dependencies = [Path(__file__), PREVIOUS / "run-review.py", PREVIOUS / "run-inventory-counterexample.py",
                    review.BASE, ROOT / "handoff/REVIEW-codex-b08-admission-2026-10-08-evidence/run-review.py",
                    ROOT / "handoff/B08-admission-2-evidence-claude-2026-10-09/inventory-mutants.py"]
    report = {"head": base.subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
              "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "go_version": base.subprocess.check_output([go, "version"], text=True).strip(),
              "source_before": before, "stand": str(stand), "steps": [], "checks": {},
              "runner_hashes": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in dependencies}}
    (out / "sources.sha256").write_text("".join(f"{h}  {p}\n" for p, h in before.items()))
    (out / "reviewed.diff").write_text(base.subprocess.check_output(
        ["git", "diff", "--", review.SOURCE], cwd=ROOT, text=True))
    stop = threading.Event()
    sampler = threading.Thread(target=base.sample_memory, args=(out / "memory.tsv", stop), daemon=True)
    sampler.start()
    wall, mono = time.time(), time.monotonic()

    def run(name, command, timeout=620):
        print("start: " + name, flush=True)
        record, text = base.run(command, ROOT, env, out / (name + ".txt"), timeout)
        record["name"] = name
        report["steps"].append(record)
        print(name + ": exit " + str(record["exit"]), flush=True)
        return record, text

    def test(name, selection, overlay=None):
        command = [go, "test", "-buildvcs=false", "-race", "-tags", "b08", "-count=1", "-v", "-timeout=10m"]
        if overlay:
            command.append("-overlay=" + str(overlay))
        return run(name, command + ["-run=" + selection, review.PKG])

    def overlay_test(name, source, needle, replacement, selection):
        original = (ROOT / source).read_text()
        if original.count(needle) != 1:
            raise RuntimeError("non-unique overlay anchor: " + name)
        changed = original.replace(needle, replacement, 1)
        (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
            original.splitlines(True), changed.splitlines(True), fromfile=source, tofile=source + " (overlay)")))
        with tempfile.TemporaryDirectory(prefix="aprime-ad2-recheck-overlay-") as directory:
            folder = Path(directory)
            altered = folder / Path(source).name
            altered.write_text(changed)
            overlay = folder / "overlay.json"
            overlay.write_text(json.dumps({"Replace": {str(ROOT / source): str(altered)}}))
            return test(name, selection, overlay)

    def check(name, ok):
        report["checks"][name] = bool(ok)
        if not ok:
            raise RuntimeError("failed check: " + name)

    def semantic_failure(record, text, test_name, diagnostic):
        return (record["exit"] == 1 and not record["timed_out"] and not record["suspended"]
                and "[build failed]" not in text and "[setup failed]" not in text
                and "WARNING: DATA RACE" not in text and "--- FAIL: " + test_name + " " in text
                and diagnostic in text)

    completed = False
    try:
        record, text = test("inventory-baseline", "^TestInventoryCompleteness$")
        check("inventory_nine_cases", record["exit"] == 0 and text.count("--- PASS: TestInventoryCompleteness/") == 9)
        # Read only the literal mutation table; importing this author script would run it.
        tree = ast.parse(dependencies[-1].read_text())
        table = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == "M" for target in node.targets))
        for name, (needle, replacement, expected) in table.items():
            record, text = overlay_test(name, review.SOURCE, needle, replacement, "^TestInventoryCompleteness$")
            check(name, semantic_failure(record, text, "TestInventoryCompleteness", "inventoryGap error <nil>, want accepted=false")
                  and all("--- FAIL: TestInventoryCompleteness/" + subtest + " " in text for subtest in expected))
        record, text = overlay_test("without-ambiguity", "conformance/b08ext/ambiguity_test.go",
                                   (ROOT / "conformance/b08ext/ambiguity_test.go").read_text(),
                                   "//go:build b08\n\npackage b08ext_test\n",
                                   "^Test(InventoryCompleteness|PreconditionRefusalPredicate)$")
        check("al03_without_ambiguity", record["exit"] == 0 and "--- PASS: TestInventoryCompleteness " in text
              and "--- PASS: TestPreconditionRefusalPredicate " in text)
        record, _ = run("stand-up", ["bash", str(helper), "up"], 420)
        check("stand_up", record["exit"] == 0)
        shutil.copyfile(stand / "manifest.txt", out / "stand-manifest.txt")
        record, text = test("baseline-new-race", "^TestAdmission(A04|A05|A08|A10)")
        check("new_four_race_baseline", record["exit"] == 0 and all("--- PASS: " + name + " " in text for name in review.TESTS))
        for name, source, needle, replacement, test_name, diagnostic in review.MUTANTS[:5]:
            record, text = overlay_test(name, source, needle, replacement, "^" + test_name + "$")
            check(name, semantic_failure(record, text, test_name, diagnostic))
        record, text = overlay_test("a04-suppress-short-request-io", review.API, review.FAULT_ANCHOR,
                                   review.FAULT_REPLY, "^" + review.TESTS[0] + "$")
        check("ad2_01_original_counterexample_rejected", semantic_failure(record, text, review.TESTS[0],
              "NOT EXERCISED: the tarpit saw no webhook connection on short-deadline attempt 0")
              and text.count("REVIEW: synthetic short-deadline 504; request deliberately not sent") == 1)
        record, text = overlay_test("a08-unread-inventory", inventory.API, inventory.ANCHOR,
                                   inventory.REPLACEMENT, "^" + inventory.TEST + "$")
        check("ad2_02_original_counterexample_rejected", semantic_failure(record, text, inventory.TEST,
              "INCONCLUSIVE: the before inventory is not a configuration snapshot: unread collections")
              and text.count("REVIEW: admission inventory LIST deliberately returns 403") == 6)
        # Also isolate the AFTER call: successful first snapshot must not mask a failed second one.
        after_only = inventory.REPLACEMENT.replace(
            '\t\tfmt.Println("REVIEW: admission inventory LIST deliberately returns 403")',
            '\t\treviewLists++\n\t\tif reviewLists <= 6 {\n\t\t\treturn api.reviewRealSend(method, path, contentType, body)\n\t\t}\n'
            '\t\tfmt.Println("REVIEW: admission inventory LIST deliberately returns 403")', 1)
        after_only = "var reviewLists int\n\n" + after_only + "\n\treturn api.reviewRealSend(method, path, contentType, body)\n}\n\n" + review.FAULT_ANCHOR.replace("send(", "reviewRealSend(")
        record, text = overlay_test("a08-after-inventory-unread", inventory.API, inventory.ANCHOR,
                                   after_only, "^" + inventory.TEST + "$")
        check("ad2_02_after_snapshot_rejected", semantic_failure(record, text, inventory.TEST,
              "INCONCLUSIVE: the after inventory is not a configuration snapshot: unread collections")
              and text.count("REVIEW: admission inventory LIST deliberately returns 403") == 6)
        old = dependencies[-2]
        record, _ = run("old-admission-regression", [sys.executable, "-I", "-B", str(old), "--endpoint",
                                                  env["APRIME_B08_ENDPOINT"], "--output", str(out / "old-regression")], 1800)
        live = json.loads((out / "old-regression/run.json").read_text())
        results = {result["name"]: result["exit"] for result in live["results"]}
        check("old_regression_runner", record["exit"] == 0 and results["baseline"] == 0 and live["source_unchanged"])
        check("old_al01", results["a09-malformed-kind"] == 1 and "FAIL wrong reason" in (out / "old-regression/a09-malformed-kind.txt").read_text())
        check("old_al02", results["a01-retained-replicas"] == 1 and "K13 migration left replicas ownership with the executor" in (out / "old-regression/a01-retained-replicas.txt").read_text())
        check("old_six_author_mutants", len(live["author_mutants"]) == 6 and all(result["killed_for_expected_reason"] for result in live["author_mutants"]))
        completed = True
    except Exception as error:
        report["error"] = str(error)
        print("recheck error: " + str(error), flush=True)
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
        stop.set()
        sampler.join()
        report["source_after"] = base.hashes(ROOT)
        report["source_unchanged"] = before == report["source_after"]
        report["host_suspended"] = time.time() - wall - (time.monotonic() - mono) > base.SUSPEND_GAP or any(step["suspended"] for step in report["steps"])
        report["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        report["accepted_checks"] = completed and report["cleanup_passed"] and report["source_unchanged"] and not report["host_suspended"]
        (out / "recheck.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({key: report.get(key) for key in ["accepted_checks", "cleanup_passed", "source_unchanged", "host_suspended"]}), flush=True)
    raise SystemExit(0 if report["accepted_checks"] else 1)


if __name__ == "__main__":
    main()
