#!/usr/bin/env python3
"""Reproduce the stale-manifest defect and reject altered reviewed inputs.

Run from any directory with Python -I -B. Each case copies only the stored
recovery evidence and its public inputs into a temporary tree, then invokes
the actual auditor there. No PostgreSQL, Docker, original input mutation or
Git write occurs. Exit 0 means the recorded old defect and all new controls
matched their exact expected outcomes; this is author rechecking, not peer
review or evidence authenticity certification.
"""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RELATIVE = Path("handoff/WITNESS-FINALIZE-RECOVERY-codex-2026-10-16-evidence")
EVIDENCE = ROOT / RELATIVE
MESSAGE = "handoff/MESSAGE-codex-to-claude-2026-10-16.md"
OLD_RUN = Path("handoff/WITNESS-FINALIZE-codex-2026-10-16-evidence/run1/run.json")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def copy_input(root, relative):
    """Copy one pinned public file, preserving its repository-relative name."""
    destination = root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / relative, destination)


def run_case(name):
    """Exercise a real auditor in isolation; return exact output and oracle."""
    with tempfile.TemporaryDirectory(prefix="aprime-manifest-control-") as directory:
        root = Path(directory)
        evidence = root / RELATIVE
        # Ignored local files must not conceal an incomplete Git package.
        if name == "before_missing_committed_transcripts":
            paths = json.loads((HERE / "before/recovery-tracked-paths.json").read_text())
        else:
            paths = subprocess.check_output(["git", "ls-files", "--", str(RELATIVE)], cwd=ROOT, text=True).splitlines()
        for relative in paths:
            copy_input(root, relative)
        manifest = json.loads((EVIDENCE / "reviewed.json").read_text())
        run = json.loads((EVIDENCE / "run1/run.json").read_text())
        for relative in set(run["sources_before"]) | set(manifest) | {str(OLD_RUN)}:
            copy_input(root, relative)
        diagnostic = None
        if name in ("before_stale_manifest_accepted", "before_missing_committed_transcripts"):
            shutil.copyfile(HERE / "before/audit.py", evidence / "audit.py")
            shutil.copyfile(HERE / "before/reviewed.json", evidence / "reviewed.json")
            old = json.loads((evidence / "reviewed.json").read_text())
            assert sha((root / MESSAGE).read_bytes()) != old[MESSAGE]
            if name == "before_missing_committed_transcripts":
                diagnostic = "FileNotFoundError"
        elif name == "changed_document":
            with (root / MESSAGE).open("a") as document:
                document.write("\nUnreviewed change.\n")
            diagnostic = "reviewed input hash mismatch: " + MESSAGE
        elif name == "wrong_digest":
            manifest[MESSAGE] = "0" * 64
            (evidence / "reviewed.json").write_text(json.dumps(manifest) + "\n")
            diagnostic = "reviewed input hash mismatch: " + MESSAGE
        elif name == "missing_manifest_entry":
            manifest.pop(MESSAGE)
            (evidence / "reviewed.json").write_text(json.dumps(manifest) + "\n")
            diagnostic = "reviewed manifest inventory mismatch"
        else:
            assert name == "current_inputs_accepted"
        # The copied auditor sets cwd to its temporary ROOT for git show.
        # Resolve only immutable objects from the real repository; do not
        # initialize or write a Git repository in either tree.
        git_dir = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=ROOT, text=True).strip()
        environment = dict(os.environ, GIT_DIR=git_dir, GIT_WORK_TREE=str(root))
        result = subprocess.run([sys.executable, "-I", "-B", str(evidence / "audit.py")],
                                cwd=ROOT, env=environment, capture_output=True, text=True, timeout=30)
        output = result.stdout + result.stderr
        if diagnostic:
            accepted = result.returncode == 1 and diagnostic in result.stderr
            if name == "before_missing_committed_transcripts":
                accepted = accepted and "test-2026-09-22-witness-freshness.postgresql.sql.log" in result.stderr
        else:
            accepted = result.returncode == 0 and "16 mutants, 30 GREEN, 31 regressions" in result.stdout
            if name == "current_inputs_accepted" and accepted:
                audited = json.loads((evidence / "audit.json").read_text())
                accepted = audited.get("reviewed_inputs_verified") == 7
        (HERE / (name + ".log")).write_text(output)
        return {"name": name, "exit_code": result.returncode, "accepted": accepted,
                "diagnostic": diagnostic, "log_sha256": sha(output.encode())}


def main():
    """Require the old RED demonstration and every current positive/negative control."""
    inputs = set(json.loads((EVIDENCE / "reviewed.json").read_text()))
    inputs.update(json.loads((EVIDENCE / "run1/run.json").read_text())["sources_before"])
    before = {path: sha((ROOT / path).read_bytes()) for path in inputs}
    cases = [run_case(name) for name in ["before_stale_manifest_accepted", "before_missing_committed_transcripts",
             "current_inputs_accepted", "changed_document", "wrong_digest", "missing_manifest_entry"]]
    after = {path: sha((ROOT / path).read_bytes()) for path in inputs}
    report = {"accepted": all(case["accepted"] for case in cases) and before == after,
              "author_recheck": True, "old_defect_reproduced": cases[0]["accepted"],
              "old_packaging_defect_reproduced": cases[1]["accepted"],
              "cases": cases, "docker_used": False, "original_inputs_modified": before != after,
              "auditor_sha256": sha((EVIDENCE / "audit.py").read_bytes()),
              "reviewed_manifest_sha256": sha((EVIDENCE / "reviewed.json").read_bytes())}
    (HERE / "manifest-controls.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"accepted": report["accepted"], "cases": len(cases),
                      "old_defect_reproduced": report["old_defect_reproduced"]}))
    raise SystemExit(0 if report["accepted"] else 1)


if __name__ == "__main__":
    main()
