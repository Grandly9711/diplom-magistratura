#!/usr/bin/env python3
"""Run the three SQL evidence auditors using files from the Git index only.

The operator runs Python -I -B before committing a reviewed slice. All copied
bytes come from git show :path; ignored working-tree files cannot fill gaps.
Auditors execute in a disposable directory with read-only access to the real
Git object database for their historical comparisons. No Docker, database or
Git write is performed. A missing transcript or failed auditor is a failure.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PACKAGES = ["ATTEMPT-JOURNAL", "WITNESS-FINALIZE", "WITNESS-FINALIZE-RECOVERY"]


def staged(path):
    return subprocess.check_output(["git", "show", ":" + path], cwd=ROOT)


def main():
    """Require all committed evidence dependencies and all three successful audits."""
    audit_dirs = [f"handoff/{name}-codex-2026-10-16-evidence" for name in PACKAGES]
    prefixes = [*audit_dirs, "conformance/operationstore/postgresql", "sql/operationstore",
                "handoff/witness-signature-check-2026-09-28"]
    paths = set(subprocess.check_output(["git", "ls-files", "--", *prefixes], cwd=ROOT, text=True).splitlines())
    paths.update(json.loads(staged(audit_dirs[-1] + "/reviewed.json")))
    results = []
    with tempfile.TemporaryDirectory(prefix="aprime-index-audit-") as temporary:
        root = Path(temporary)
        hashes = {}
        for path in sorted(paths):
            content = staged(path)
            destination = root / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
            hashes[path] = hashlib.sha256(content).hexdigest()
        git_dir = subprocess.check_output(["git", "rev-parse", "--absolute-git-dir"], cwd=ROOT, text=True).strip()
        environment = dict(os.environ, GIT_DIR=git_dir, GIT_WORK_TREE=str(root))
        for directory in audit_dirs:
            command = [sys.executable, "-I", "-B", str(root / directory / "audit.py")]
            result = subprocess.run(command, cwd=root, env=environment, capture_output=True, text=True, timeout=30)
            output = result.stdout + result.stderr
            log = HERE / (Path(directory).name + "-index.log")
            log.write_text(output)
            results.append({"auditor": directory + "/audit.py", "exit_code": result.returncode,
                            "accepted": result.returncode == 0,
                            "log_sha256": hashlib.sha256(output.encode()).hexdigest()})
    report = {"accepted": all(result["accepted"] for result in results), "author_recheck": True,
              "input_source": "git index blobs only", "ignored_files_copied": False,
              "copied_files": len(paths), "input_sha256": hashes, "results": results}
    (HERE / "index-audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"accepted": report["accepted"], "auditors": len(results), "copied_files": len(paths)}))
    raise SystemExit(0 if report["accepted"] else 1)


if __name__ == "__main__":
    main()
