#!/usr/bin/env python3
"""Check TargetSpec and plan metadata guards through semantic Go overlays.

Run from the repository root with --output naming a new directory. This review
fixture requires a green pure-domain race baseline, then an expected named test
failure for every removed guard. It performs no discovery, network I/O, trust
verification or dispatch. It rejects changed sources and compilation failures.
"""

import argparse
import datetime
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


TARGET = "internal/aprime/target/spec.go"
PLAN = "internal/aprime/plan/plan.go"
SCOPE_TEST = "TestExactScopeRejectsMissingAndBroadFields"
META_TEST = "TestIncompleteMetadataNeverProducesAPlan"
UPDATE_TEST = "TestUpdateRequiresTheWholePriorBinding"
CONDITION_TEST = "TestPlanPreservesRequestAndResourceConditions"

# name, source, one exact replacement, named test and its semantic diagnostic.
MUTANTS = [
    ("missing-cluster", TARGET,
     'fields.ClusterIdentity == "" || ', "", SCOPE_TEST, "unsafe exact target accepted"),
    ("unsupported-version", TARGET,
     'fields.APIVersion != "apps/v1" || ', "", SCOPE_TEST, "unsafe exact target accepted"),
    ("unsupported-kind", TARGET,
     'fields.Kind != "Deployment" ||', "false ||", SCOPE_TEST, "unsafe exact target accepted"),
    ("namespace-default-allowed", TARGET,
     '!label.MatchString(fields.Namespace)', "false", SCOPE_TEST, "unsafe exact target accepted"),
    ("broad-deployment-name", TARGET,
     '!subdomain.MatchString(fields.Name)', "false", SCOPE_TEST, "unsafe exact target accepted"),
    ("broad-container-name", TARGET,
     '!label.MatchString(fields.Container)', "false", SCOPE_TEST, "unsafe exact target accepted"),
    ("oversized-deployment-name", TARGET,
     'len(fields.Name) > 253', "false", "TestNamesKeepKubernetesLimits", "oversized deployment accepted"),
    ("target-overwrites-namespace", TARGET,
     '\treturn TargetSpec{fields: fields}, nil',
     '\tfields.Namespace = "default"\n\treturn TargetSpec{fields: fields}, nil',
     "TestTargetCopiesPreserveEveryScopeField", "target scope changed"),
    ("missing-intent-context", PLAN,
     '!reference(m.IntentRef) || ', "", META_TEST, "invalid request metadata accepted"),
    ("negative-intent-revision", PLAN,
     'm.IntentRevision < 0 || ', "", META_TEST, "invalid request metadata accepted"),
    ("unknown-transport", PLAN,
     '\tdefault:\n\t\treturn false\n\t}', '\tdefault:\n\t\treturn true\n\t}',
     META_TEST, "invalid request metadata accepted"),
    ("create-with-foreign-absence", PLAN,
     'if absent.Target != metadata.Target {', 'if false {',
     "TestCreateRequiresTheExactAbsenceRead", "foreign absence read accepted"),
    ("create-without-read", PLAN,
     'if !reference(absent.ObservationRef) {', 'if false {',
     "TestCreateRequiresTheExactAbsenceRead", "missing absence read accepted"),
    ("create-falls-through-to-ssa", PLAN,
     'metadata: metadata, kind: Create', 'metadata: metadata, kind: Update',
     CONDITION_TEST, "Create changed action or absence condition"),
    ("update-with-foreign-read", PLAN,
     'observed.Target != metadata.Target || ', "", UPDATE_TEST, "foreign update basis accepted"),
    ("update-with-foreign-binding", PLAN,
     'binding.Target != metadata.Target {', 'false {', UPDATE_TEST, "foreign update basis accepted"),
    ("update-without-read", PLAN,
     '!reference(observed.ObservationRef) || ', "", UPDATE_TEST, "unsafe update precondition accepted"),
    ("update-without-binding", PLAN,
     '!reference(binding.BindingRef) ||', 'false ||', UPDATE_TEST, "unsafe update precondition accepted"),
    ("update-without-uid", PLAN,
     '!reference(observed.UID) || ', "", UPDATE_TEST, "unsafe update precondition accepted"),
    ("update-without-rv", PLAN,
     '!reference(observed.ResourceVersion) ||', 'false ||', UPDATE_TEST, "unsafe update precondition accepted"),
    ("update-with-recreated-uid", PLAN,
     'observed.UID != binding.UID || ', "", UPDATE_TEST, "unsafe update precondition accepted"),
    ("update-with-foreign-owner", PLAN,
     'observed.OwnerRef != metadata.OwnerRef || ', "", UPDATE_TEST, "unsafe update precondition accepted"),
    ("update-with-wrong-bound-owner", PLAN,
     'binding.OwnerRef != metadata.OwnerRef {', 'false {', UPDATE_TEST, "unsafe update precondition accepted"),
    ("update-drops-rv", PLAN,
     'ResourceVersion: observed.ResourceVersion', 'ResourceVersion: ""',
     CONDITION_TEST, "Update changed action or exact UID/RV/binding condition"),
    ("update-uses-absence-condition", PLAN,
     'Presence: MustBeOwned', 'Presence: MustBeAbsent',
     CONDITION_TEST, "Update changed action or exact UID/RV/binding condition"),
    ("matches-another-effect-or-plan", PLAN,
     'p.metadata.Identity != e.Identity()', 'p.metadata.Identity.OperationID != e.Identity().OperationID',
     "TestPlanMatchesOnlyTheExactEffect", "wrong Effect relationship accepted"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    watched = sorted(root.glob("internal/aprime/**/*.go"))

    def hashes():
        return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in watched}

    before = hashes()
    original = {p: (root / p).read_text() for p in (TARGET, PLAN)}
    go = shutil.which("go")
    if not go:
        raise SystemExit("go unavailable")
    report = {"started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
              "go_version": subprocess.check_output([go, "version"], text=True).strip(),
              "sources_before": before, "mutants": []}
    (output / "sources.sha256").write_text("".join(f"{h}  {p}\n" for p, h in before.items()))

    def run(name, command):
        result = subprocess.run(command, cwd=root, env=os.environ, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        (output / (name + ".txt")).write_text(result.stdout)
        return {"name": name, "command": command, "exit": result.returncode}, result.stdout

    baseline, _ = run("baseline-race", [go, "test", "-buildvcs=false", "-race", "-count=1", "-v", "./internal/aprime/..."])
    report["baseline"] = baseline
    if baseline["exit"]:
        (output / "run.json").write_text(json.dumps(report, indent=2) + "\n")
        raise SystemExit("unmodified baseline failed")
    with tempfile.TemporaryDirectory(prefix="aprime-plan-mutants-") as directory:
        temporary = Path(directory)
        for name, source, old, new, test, diagnostic in MUTANTS:
            if original[source].count(old) != 1:
                raise SystemExit("mutation anchor changed: " + name)
            changed = original[source].replace(old, new)
            replacement = temporary / (name + ".go")
            replacement.write_text(changed)
            overlay = temporary / (name + ".json")
            overlay.write_text(json.dumps({"Replace": {str(root / source): str(replacement)}}))
            package = "./" + str(Path(source).parent)
            command = [go, "test", "-buildvcs=false", "-count=1", "-v", "-overlay", str(overlay),
                       "-run", "^" + test + "$", package]
            result, log = run(name, command)
            result["test"] = test
            result["killed_for_expected_reason"] = (
                result["exit"] == 1 and "--- FAIL: " + test in log and diagnostic in log
                and "build failed" not in log and "setup failed" not in log)
            (output / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original[source].splitlines(True), changed.splitlines(True), fromfile=source, tofile="mutant/" + source)))
            report["mutants"].append(result)
            (output / "run.json").write_text(json.dumps(report, indent=2) + "\n")
            print(json.dumps({k: result[k] for k in ("name", "exit", "killed_for_expected_reason")}), flush=True)
    report["sources_after"] = hashes()
    report["sources_unchanged"] = before == report["sources_after"]
    report["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (output / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(0 if report["sources_unchanged"] and all(m["killed_for_expected_reason"] for m in report["mutants"]) else 1)


if __name__ == "__main__":
    main()
