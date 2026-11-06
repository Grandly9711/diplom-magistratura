#!/usr/bin/env python3
"""Independently exercise admission tests on an explicitly disposable endpoint.

The operator must first create a fresh kind stand using b08-kind-stand.sh. This
runner neither creates nor selects a cluster and never reads ambient kubeconfig.
Original tests and source files remain unchanged; adversarial cases use overlays.
Only the lab's Deployment and admission objects are created by the peer tests.
"""

import argparse
import datetime
import difflib
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.parse


def main():
    """Record the exact baseline and counterexamples, rejecting source drift."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    url = urllib.parse.urlparse(args.endpoint)
    try:
        address = ipaddress.ip_address(url.hostname)
        port = url.port
    except ValueError:
        parser.error("endpoint must be a literal loopback IP with a port")
    if (url.scheme != "http" or not address.is_loopback or not port
            or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment):
        parser.error("endpoint must be an explicit HTTP loopback IP:port")
    if os.environ.get("APRIME_B08_DISPOSABLE") != "true":
        parser.error("operator must explicitly set APRIME_B08_DISPOSABLE=true")
    root = Path(__file__).resolve().parents[2]
    source = root / "conformance/b08ext/admission_test.go"
    original = source.read_text()
    paths = sorted(root.glob("conformance/b08ext/*.go"))
    paths.append(root / "scripts/b08-kind-stand.sh")
    before = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    go = shutil.which("go")
    if go is None:
        parser.error("go not available")
    env = os.environ.copy()
    env.update(APRIME_B08_ENDPOINT=args.endpoint, APRIME_B08_CONTROLLERS="true")
    common = [go, "test", "-buildvcs=false", "-tags", "b08", "-count=1", "-v", "-timeout", "10m"]
    metadata = {
        "started_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "go_version": subprocess.check_output([go, "version"], text=True).strip(),
        "endpoint": args.endpoint, "source_before": before, "results": [],
    }
    (output / "sources.sha256").write_text("".join(f"{digest}  {name}\n" for name, digest in before.items()))

    def run(name, selection, replacement=None):
        command = common + ["-run", selection]
        if replacement is not None:
            (output / (name + ".diff")).write_text("".join(difflib.unified_diff(
                original.splitlines(True), replacement.splitlines(True),
                fromfile="admission_test.go", tofile="overlay/admission_test.go")))
            changed = temporary / (name + ".go")
            changed.write_text(replacement)
            overlay = temporary / (name + ".json")
            overlay.write_text(json.dumps({"Replace": {str(source): str(changed)}}))
            command += ["-overlay", str(overlay)]
        command += ["./conformance/b08ext"]
        print(json.dumps({"started": name, "command": command}), flush=True)
        process = subprocess.run(command, cwd=root, env=env, text=True,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=660)
        (output / (name + ".txt")).write_text(process.stdout)
        result = {"name": name, "command": command, "exit": process.returncode}
        metadata["results"].append(result)
        (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
        print(json.dumps(result), flush=True)
        return process

    def replace(old, new):
        if original.count(old) != 1:
            raise RuntimeError("mutation anchor changed: " + old)
        return original.replace(old, new)

    with tempfile.TemporaryDirectory(prefix="aprime-admission-review-overlay-") as directory:
        temporary = Path(directory)
        baseline = run("baseline", "^TestAdmission")
        if baseline.returncode:
            raise SystemExit("baseline failed; inspect preserved log before further mutation")

        # Same protected objects, valid fresh controls, but deliberately malformed
        # negative requests: an unrelated decoding error must not prove UID/RV.
        invalid = replace("\t\t\tif !a09Precond {",
                          '\t\t\tif variant != "fresh" {\n\t\t\t\tbody["kind"] = "ConfigMap"\n\t\t\t}\n\t\t\tif !a09Precond {')
        malformed = run("a09-malformed-kind", "^TestAdmissionA09PreconditionsUnderProfile$", invalid)
        metadata["a09_counterexample_confirmed"] = (
            malformed.returncode == 0 and 'reason="BadRequest"' in malformed.stdout)

        # K13 requires releasing replicas ownership before U. Removing the one
        # remove operation must be detected at M, even if replicas remain 1.
        retained = replace('\t\t\tpatch = append(patch, map[string]any{"op": "remove", "path": at + "/fieldsV1/f:spec/f:replicas"})',
                           '\t\t\t// Review mutant: do not release replicas ownership.')
        anchor = '\t\tcheck("migration", m, http.StatusOK)'
        if retained.count(anchor) != 1:
            raise RuntimeError("replicas observation anchor changed")
        retained = retained.replace(anchor, anchor + '\n\t\t_, reviewOwn := ownEntry(t, m.object)\n\t\treviewSpec, _ := objectField(t, reviewOwn, "fieldsV1")["f:spec"].(map[string]any)\n\t\t_, reviewOwnsReplicas := reviewSpec["f:replicas"]\n\t\tt.Logf("REVIEW migration still owns replicas: %v", reviewOwnsReplicas)')
        replicas = run("a01-retained-replicas", "^TestAdmissionA01Invocation$", retained)
        metadata["a01_counterexample_confirmed"] = (
            replicas.returncode == 0 and "REVIEW migration still owns replicas: true" in replicas.stdout)

        author_mutants = [
            ("author-a01-selector", "a01Matches  = true", "a01Matches  = false", "A01Invocation", "NOT EXERCISED"),
            ("author-a02-warn", 'a02Action   = "Deny"', 'a02Action   = "Warn"', "A02ValidatingDeny", "G-ADM 1 violated"),
            ("author-a03-ignore", 'a03Failure  = "Fail"', 'a03Failure  = "Ignore"', "A03WebhookCallFailure", "G-ADM 1 violated"),
            ("author-a06-image-only", "a06Full     = true", "a06Full     = false", "A06MutatingSidecar", "NOT REFUTED"),
            ("author-a09-no-preconditions", "a09Precond  = true", "a09Precond  = false", "A09PreconditionsUnderProfile", "G-ADM 3 violated"),
            ("author-a11-warn", 'a11Action   = "Deny"', 'a11Action   = "Warn"', "A11MigrationDenied", "G-ADM 1 violated"),
        ]
        kills = []
        for name, old, new, test, diagnostic in author_mutants:
            process = run(name, "^TestAdmission" + test + "$", replace(old, new))
            kills.append({"name": name, "killed_for_expected_reason": process.returncode == 1
                          and diagnostic in process.stdout and "build failed" not in process.stdout})
        metadata["author_mutants"] = kills
    after = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    metadata["source_after"] = after
    metadata["source_unchanged"] = before == after
    metadata["finished_at_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (output / "run.json").write_text(json.dumps(metadata, indent=2) + "\n")
    if before != after or not all(k["killed_for_expected_reason"] for k in kills):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
