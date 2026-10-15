"""Check this document-only slice against its pinned inputs; no DG case runs.

The slice owner or reviewer invokes this from any directory. It writes a small
JSON report, exits nonzero on changed inputs/broken local links/format drift,
and grants no runtime authority or acceptance to the described protocol.
"""

import hashlib
import json
from pathlib import Path
import re
import subprocess


EVIDENCE = Path(__file__).resolve().parent
ROOT = EVIDENCE.parents[1]
DOCUMENTS = [
    ROOT / "handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md",
    ROOT / "handoff/HANDOFF-codex-dispatch-gate-store-boundary-2026-10-15.md",
    ROOT / "handoff/REVIEW-RESPONSE-codex-dispatch-gate-store-boundary-2026-10-15.md",
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    inputs = json.loads((EVIDENCE / "inputs.json").read_text(encoding="utf-8"))
    revision_inputs = json.loads((EVIDENCE / "revision2-inputs.json").read_text(encoding="utf-8"))
    errors = []
    checks = {
        "kind": "document checks only; no model/PostgreSQL/PEP/live tests",
        "revision": 2,
        "previous_checks": "revision1/checks.json",
        "previous_spec_sha256": revision_inputs["previous_spec_sha256"],
        "base": inputs["base"],
        "source_sha256": {},
        "input_hashes_unchanged": {},
        "review_and_archive_unchanged": {},
        "commands": [],
        "runtime_gates": "DG/AC/CT/B3 NOT RUN; B3 disabled",
    }
    for name, expected in inputs["inputs"].items():
        path = ROOT / name
        unchanged = path.is_file() and digest(path) == expected
        checks["input_hashes_unchanged"][name] = unchanged
        if not unchanged:
            errors.append(f"changed/missing pinned input: {name}")

    for name, expected in (revision_inputs["review"] | revision_inputs["archive"]).items():
        path = ROOT / name
        unchanged = path.is_file() and digest(path) == expected
        checks["review_and_archive_unchanged"][name] = unchanged
        if not unchanged:
            errors.append(f"changed/missing review or archive: {name}")

    for path in DOCUMENTS:
        name = str(path.relative_to(ROOT))
        checks["source_sha256"][name] = digest(path)
        data = path.read_bytes()
        content = data.decode("utf-8", errors="strict")
        if b"\r" in data or not data.endswith(b"\n"):
            errors.append(f"not LF with final newline: {name}")
        for lineno, line in enumerate(content.splitlines(), 1):
            if line != line.rstrip():
                errors.append(f"trailing whitespace: {name}:{lineno}")
        # These two documents use inline local file links, without titles.
        # Report/inputs are generated artifacts and checked after writing them.
        for target in re.findall(r"\]\(([^)]+)\)", content):
            if "://" in target or target.startswith("#"):
                continue
            linked = path.parent / target.split("#", 1)[0]
            if linked.resolve() == (EVIDENCE / "checks.json").resolve():
                continue
            if not linked.is_file():
                errors.append(f"missing link: {name} -> {target}")

    spec = DOCUMENTS[0].read_text(encoding="utf-8")
    dg_ids = re.findall(r"^\| (DG-\d{2}) \|", spec, re.MULTILINE)
    checks["planned_dg_ids"] = dg_ids
    if dg_ids != [f"DG-{number:02d}" for number in range(1, 28)]:
        errors.append("DG matrix must contain DG-01..27 exactly once, in order")
    for token in [
        "NOT RUN", "B3 выключен", "спецификация", "marker_tail", "closed_barrier_version",
        "ConsumeDispatchUse", "RefuseUnusedDispatch", "NeverAuthorizedProof", "AbortChange",
        "PhysicalClusterID", "use_ledger_version", "scope_set_version",
    ]:
        if token not in spec:
            errors.append(f"missing required status/binding text: {token}")
    if "| `CheckDispatchUse` |" in spec:
        errors.append("old read-only use-site operation remains in port table")

    commands = [
        ["git", "diff", "--check"],
        [
            "git", "diff", "--exit-code", inputs["base"], "--", ".",
            ":(exclude)handoff/DISPATCH-GATE-STORE-BOUNDARY-codex-2026-10-15.md",
            ":(exclude)handoff/HANDOFF-codex-dispatch-gate-store-boundary-2026-10-15.md",
            ":(exclude)handoff/REVIEW-RESPONSE-codex-dispatch-gate-store-boundary-2026-10-15.md",
            ":(exclude)handoff/REVIEW-claude-dispatch-gate-store-boundary-2026-10-15.md",
            ":(exclude)handoff/DISPATCH-GATE-BOUNDARY-codex-2026-10-15-evidence/",
        ],
    ]
    for command in commands:
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
        checks["commands"].append({
            "argv": command,
            "exit_code": result.returncode,
            "output": result.stdout + result.stderr,
        })
        if result.returncode != 0:
            errors.append(f"command failed: {command}")

    # Include the checker in the reviewed source manifest; no self-hash in file.
    checks["source_sha256"][str(Path(__file__).resolve().relative_to(ROOT))] = digest(Path(__file__))
    checks["source_sha256"][str((EVIDENCE / "revision2-inputs.json").relative_to(ROOT))] = digest(EVIDENCE / "revision2-inputs.json")
    checks["errors"] = errors
    checks["passed"] = not errors
    (EVIDENCE / "checks.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"passed": not errors, "planned_cases": len(dg_ids), "errors": errors}, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
