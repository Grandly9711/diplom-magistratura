#!/usr/bin/env python3
"""Verify historical protocol evidence on a fixed Git tree, without changing it.

The operator supplies a new output directory. Git is read-only; old audit code
runs in a disposable exported tree. Three SHA-pinned auditors receive one narrow
in-memory policy adjustment: local WIP/config preservation is out of scope.
Those claims remain explicitly unverified. This is stored evidence consistency,
not a fresh test run, independent review, or reproduction of every original claim.
"""
import argparse
import ast
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
archive = runpy.run_path(str(ROOT / "scripts/archived-evidence.py"))
REVISION = "45512a800a3db5471acf5e532b513176fa11b4a1"
PROFILE = "historical-protocol-evidence-v1"
NAMES = (
    "SELF-REVIEW-finalization", "READ-SNAPSHOT", "SCOPED-READ-AUTHORITY",
    "MATERIALIZATION", "SQL-PROJECTION", "GO-PG-READER", "WRITE-CONTEXT",
    "INITIAL-ATTEMPT", "GO-INITIAL-WRITER", "GO-ATTEMPT-READER",
    "UNCERTAIN-ATTEMPT", "GO-UNCERTAINTY-WRITER", "UNCERTAINTY-SERVICE",
)
# Exact path and claimed data digests from the original declarations.
LOCAL_CLAIM_PINS = {
    "4e68a1f32b6f8d2d731d5d9a7aed51a3cbf67f2f15e68ac029f1ff7c2f87acab":
        "0fdb3f8902feecdd5f352b39b9cbb383d4768e4020e45e57c3dbc80fd5a3a21a",
    "31dd66186780a86405b8fd140c1c877f6ddd9c609072886185025e864bc21c4e":
        "05f2617b948f481d7a3543649e2c784dcc3e24faeaa987eb72370f3ec8e8126e",
}
# Source pins make this a policy for exactly these archived auditors, not a
# general facility for suppressing missing inputs in future evidence.
ADJUSTED = {
    "GO-PG-READER": ("806049124cff922ea06d2755bcd776b518fd2c041d9d5cb70b9d65eb38002dca", "foreign.items()"),
    "WRITE-CONTEXT": ("1b94894e571c01b53f67a98d6ae3c843deea001a1bf535a4f9ef03c33c22f696", "packaging['current_files'].items()"),
    "INITIAL-ATTEMPT": ("0f3b363ef4c4141b4c2dab93fdfd24c1ec29eb4281ccb0e7360b7c1cad5474b7", "package['current_files'].items()"),
}
DERIVED = {name: "checks.json" for name in NAMES[:5]}


def require(ok, message):
    """Reject a failed integrity/policy condition even under python -O."""
    if not ok:
        raise RuntimeError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def packet(name):
    require(name in NAMES, "unknown historical packet")
    date = "2026-10-18" if name == "UNCERTAINTY-SERVICE" else "2026-10-17"
    alias = f"{name}-implementation-{date}-evidence"
    return Path("handoff") / archive["entry"](alias, REVISION).name


def local_claims(tree, name, manifest):
    """Recover the original excluded paths from their pinned declarations."""
    def path_digest(key):
        return hashlib.sha256(key.encode()).hexdigest()

    if name == "GO-PG-READER":
        declarations = [node for node in ast.walk(tree) if isinstance(node, ast.Assign) and
                        len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "foreign"]
        require(len(declarations) == 1, "local-preservation declaration changed")
        claims = ast.literal_eval(declarations[0].value)
    else:
        claims = {key: value for key, value in manifest["current_files"].items() if path_digest(key) in LOCAL_CLAIM_PINS}
    require({path_digest(key): value for key, value in claims.items()} == LOCAL_CLAIM_PINS,
            "local-preservation path/digest changed")
    return claims


def scoped_auditor(source, name, manifest):
    """Keep every original assertion; guard one known local-preservation loop.

    The worker calls this only for three pinned sources. No hash is fabricated,
    metadata rewritten, or assertion removed. The excluded paths/digests are
    checked against their original declaration and reported by the parent.
    """
    digest, expression = ADJUSTED[name]
    require(hashlib.sha256(source).hexdigest() == digest, "adjusted auditor source pin changed")
    tree = ast.parse(source)
    expected = ast.dump(ast.parse(expression, mode="eval").body)
    loops = [node for node in ast.walk(tree) if isinstance(node, ast.For) and ast.dump(node.iter) == expected]
    require(len(loops) == 1, "local-preservation loop changed")
    loop = loops[0]
    require(isinstance(loop.target, ast.Tuple) and len(loop.target.elts) == 2 and
            all(isinstance(item, ast.Name) for item in loop.target.elts), "local-preservation target changed")
    claims = local_claims(tree, name, manifest)
    guard = ast.If(
        test=ast.Compare(left=ast.Name(id=loop.target.elts[0].id, ctx=ast.Load()),
                         ops=[ast.In()], comparators=[ast.Tuple(elts=[ast.Constant(key) for key in claims], ctx=ast.Load())]),
        body=[ast.Continue()], orelse=[])
    loop.body.insert(0, ast.copy_location(guard, loop))
    return ast.fix_missing_locations(tree)


def worker(tree, name):
    """Run the narrowed historical policy in an isolated Python subprocess."""
    require(sys.flags.optimize == 0, "historical assertions must be enabled")
    path = tree / packet(name) / "audit.py"
    manifest = json.loads((path.parent / "packaging.json").read_text())
    changed = scoped_auditor(path.read_bytes(), name, manifest)
    namespace = {"__file__": str(path), "__name__": "historical_protocol_audit"}
    exec(compile(changed, str(path), "exec"), namespace)
    namespace["main"]()


def packet_inventory(root):
    """List frozen packet data, excluding Python's disposable bytecode cache."""
    files = {}
    for directory in sorted((root / "handoff").iterdir()):
        if directory.name.endswith("-evidence") and directory.is_dir():
            require(not directory.is_symlink(), "symlink in evidence: " + str(directory))
            for path in directory.rglob("*"):
                if "__pycache__" in path.relative_to(directory).parts:
                    continue
                require(not path.is_symlink(), "symlink in evidence: " + str(path))
                if path.is_file():
                    files[str(path.relative_to(root))] = path
    return files


def check_packets(expected, archived, current):
    """Verify that each old packet retains its exact tree and only the archive copy."""
    for name, original in expected.items():
        require(archived.get(name) == original, "historical packet tree changed or missing: " + name)
        require(not os.path.lexists(current / "handoff" / name), "historical packet reintroduced: " + name)
    return len(expected)


@contextmanager
def original_tree():
    """Export the original layout and attach the read-only Git object store."""
    with tempfile.TemporaryDirectory(prefix="aprime-history-") as directory:
        tree = Path(directory)
        archive["export_tree"](REVISION, tree)
        git_directory = archive["git_bytes"]("rev-parse", "--absolute-git-dir").decode().strip()
        environment = dict(archive["git_environment"](), GIT_DIR=git_directory, GIT_WORK_TREE=str(tree),
                           GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1")
        yield tree, environment


def execute(command, tree, environment, output, label):
    run = subprocess.run(command, cwd=tree, env=environment, capture_output=True, text=True, timeout=90)
    (output / (label + ".stdout.txt")).write_text(run.stdout)
    (output / (label + ".stderr.txt")).write_text(run.stderr)
    return run


def verify(output):
    """Verify the fixed historical profile; return a machine-readable scope.

    Temporary writes are restricted to exported Git data and a fresh report
    directory. Current runtime tests and independent acceptance are separate.
    """
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"profile": PROFILE, "revision": REVISION, "protocol_evidence_verified": False,
              "full_original_audits_reproduced": False, "fresh_runtime_tests": False,
              "independent_review": False, "checks": []}
    try:
        with original_tree() as (tree, environment):
            expected = {name: item for name, item in archive["tree_entries"](REVISION).items()
                        if item.kind == "tree" and name.endswith("-evidence")}
            archived = {item.name: item for item in archive["catalogue"]().values()}
            report["packet_trees_checked"] = check_packets(expected, archived, ROOT)
            names = archive["git_bytes"]("ls-tree", "-r", "--name-only", "-z", REVISION, "--", "handoff")
            pinned_files = {name for name in names.decode().split("\0")
                            if name and Path(name).parts[1] in expected}
            exported_files = packet_inventory(tree)
            require(set(exported_files) == pinned_files, "exported historical packet inventory changed")
            report["packet_files_checked"] = len(exported_files)
            for name in NAMES:
                entry = {"name": name, "verified": False, "mode": "original", "excluded_claims": []}
                report["checks"].append(entry)
                path = tree / packet(name) / "audit.py"
                entry["auditor_sha256"] = sha(path)
                command = [sys.executable, "-I", "-B", str(path)]
                if name in ADJUSTED:
                    require(entry["auditor_sha256"] == ADJUSTED[name][0], "historical auditor pin changed")
                    # Preserve the original refusal as evidence, rather than
                    # making it disappear behind a successful scoped result.
                    manifest = json.loads((path.parent / "packaging.json").read_text())
                    claims = local_claims(ast.parse(path.read_bytes()), name, manifest)
                    strict = execute(command, tree, environment, output, name + ".original")
                    require(strict.returncode == 1 and "FileNotFoundError" in strict.stderr and
                            any(str(tree / key) in strict.stderr for key in claims), "unexpected original audit outcome")
                    entry["original_exit_code"] = strict.returncode
                    entry["mode"] = "protocol-evidence-only"
                    entry["excluded_claims"] = [{"path": key, "claimed_sha256": digest, "status": "not_reproduced"}
                                                for key, digest in claims.items()]
                    command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--_worker", str(tree), name]
                derived = tree / packet(name) / DERIVED[name] if name in DERIVED else None
                saved = derived.read_bytes() if derived is not None else None
                try:
                    run = execute(command, tree, environment, output, name)
                    entry["exit_code"] = run.returncode
                    require(run.returncode == 0, "historical protocol audit failed: " + name)
                    receipt = json.loads(run.stdout.splitlines()[-1])
                    require(receipt.get("accepted") is True, "missing historical audit receipt: " + name)
                    entry["verified"] = True
                finally:
                    # Some old auditors regenerate a derived checks.json. Keep
                    # those new views out of the next auditor's frozen inputs.
                    if derived is not None:
                        (output / (name + ".derived.json")).write_bytes(derived.read_bytes())
                        derived.write_bytes(saved)
            report["protocol_evidence_verified"] = True
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        report["error"] = str(error)
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--original-audit", choices=NAMES, help="run one unmodified auditor on the pinned revision")
    parser.add_argument("--require-full-original", action="store_true",
                        help="return failure while original local-preservation claims remain unreproduced")
    parser.add_argument("--_worker", nargs=2, metavar=("TREE", "NAME"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args._worker:
        worker(Path(args._worker[0]), args._worker[1])
        return 0
    if args.original_audit:
        if args.output or args.require_full_original:
            parser.error("--original-audit is a separate strict check")
        try:
            with original_tree() as (tree, environment):
                path = tree / packet(args.original_audit) / "audit.py"
                return subprocess.run([sys.executable, "-I", "-B", str(path)], cwd=tree,
                                      env=environment, timeout=90).returncode
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
            print(f"Original historical audit unavailable: {error}", file=sys.stderr)
            return 1
    if args.output is None:
        parser.error("--output is required")
    report = verify(args.output)
    print(json.dumps({key: value for key, value in report.items() if key != "checks"}, ensure_ascii=False))
    return 0 if report["protocol_evidence_verified"] and not args.require_full_original else 1


if __name__ == "__main__":
    raise SystemExit(main())
