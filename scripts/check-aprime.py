#!/usr/bin/env python3
"""Record fresh source checks separately from fixed historical evidence.

The operator supplies a new output directory and Go on PATH. Live PostgreSQL
is explicit opt-in and uses only the existing owned disposable runners. Any
failed current check or historical protocol-integrity check rejects this gate;
success never promotes unreproduced local-preservation or independent claims.
Owned source trees, root Go files and module/workspace manifests are hashed at
each command boundary. This detects observed drift, not an immutable checkout
or changes made and restored entirely inside one command. Toolchains, external
module caches and ambient configuration are outside this source inventory.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PG_MODULES = ("attemptpg", "finalizationpg", "initialpg", "uncertainpg", "uncertaintyflowpg")
SOURCE_TREES = ("cmd", "internal", "conformance", "scripts", "aprime-tui-cicada", "sql", "formal", "testdata", "vendor", "k8s/argocd",
                "handoff/witness-signature-check-2026-09-28")
ROOT_MANIFESTS = ("go.mod", "go.sum", "go.work", "go.work.sum", "handoff/archive-index.json")


def sources():
    """Hash owned inputs, including fixtures, schemas and assets of any extension.

    Exclude generated Python bytecode and Git internals only. Callers must keep
    generated reports outside these trees so output cannot mask source changes.
    """
    files = {path for path in ROOT.glob("*.go") if path.is_file()} | {
        ROOT / name for name in ROOT_MANIFESTS if (ROOT / name).is_file()}
    for directory in SOURCE_TREES:
        files.update(path for path in (ROOT / directory).rglob("*") if path.is_file() and
                     not {"__pycache__", ".git"}.intersection(path.relative_to(ROOT).parts))
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(files)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--live-postgres", action="store_true", help="run all five PG modules in disposable Docker PostgreSQL")
    parser.add_argument("--argocd", metavar="CLI", help="also evaluate SecureWorkload health with a local Argo CD CLI")
    parser.add_argument("--envtest-assets", type=Path, metavar="DIR",
                        help="test SecureWorkload status against disposable kube-apiserver and etcd binaries in DIR")
    args = parser.parse_args()
    output = args.output.resolve()
    if any(output.is_relative_to((ROOT / directory).resolve()) for directory in SOURCE_TREES):
        parser.error("--output must be outside the inventoried source trees")
    output.mkdir(parents=True, exist_ok=False)
    before = sources()
    publisher = ROOT / "internal/aprime/adapters/secureworkload"
    checks = [
        ("build", ["go", "build", "-buildvcs=false", "./..."], ROOT),
        ("vet", ["go", "vet", "-buildvcs=false", "./..."], ROOT),
        ("gofmt", ["gofmt", "-l", *("./" + path for path in before if path.endswith(".go"))], ROOT),
        ("race", ["go", "test", "-buildvcs=false", "-race", "-count=1", "-json", "./..."], ROOT),
        ("negnu-observer", ["go", "test", "-buildvcs=false", "-mod=readonly", "-race", "-count=1", "./..."],
         ROOT / "cmd/negnu"),
        ("secureworkload-status", ["go", "test", "-buildvcs=false", "-mod=readonly", "-race", "-count=1", "./..."], publisher),
        ("secureworkload-status-cli", ["go", "test", "-buildvcs=false", "-mod=readonly", "-race", "-count=1", "./..."],
         ROOT / "cmd/aprime-secureworkload-status"),
        ("secureworkload-retain-cli", ["go", "test", "-buildvcs=false", "-mod=readonly", "-race", "-count=1", "./..."],
         ROOT / "cmd/aprime-secureworkload-retain"),
        ("secureworkload-intake-cli", ["go", "test", "-buildvcs=false", "-mod=readonly", "-race", "-count=1", "./..."],
         ROOT / "cmd/aprime-secureworkload-intake"),
        ("pod-publication-registration", [sys.executable, "-I", "-B", "conformance/podoutcomeverify/test-registration.py"], ROOT),
        ("status-replay-format", [sys.executable, "-I", "-B", "conformance/gitopshealth/test-status-replay.py"], ROOT),
        ("gitops-tool-pins", [sys.executable, "-I", "-B", "conformance/gitopshealth/test-tool-pins.py"], ROOT),
        ("retain-session-accounting", [sys.executable, "-I", "-B", "conformance/releaseadmission/test-retain-sessions.py"], ROOT),
        ("retain-queue-accounting", [sys.executable, "-I", "-B", "conformance/releaseadmission/test-retain-queue.py"], ROOT),
        ("retain-lifecycle-cases", [sys.executable, "-I", "-B", "conformance/releaseadmission/test-lifecycle-cases.py"], ROOT),
        ("retain-application-requests", [sys.executable, "-I", "-B", "conformance/releaseadmission/test-application-availability.py"], ROOT),
        ("retain-profile-pair", [sys.executable, "-I", "-B", "conformance/retainpackage/test-profile-pair.py"], ROOT),
        ("postgres-receipt-tests", [sys.executable, "-I", "-B",
             "conformance/operationstore/postgresql/test-receipts.py"], ROOT),
        ("history-policy-tests", [sys.executable, "-I", "-B", "scripts/test-historical-evidence.py"], ROOT),
        ("aprime-tui", [sys.executable, "-I", "-B", "scripts/test-aprime-tui.py"], ROOT),
        ("evidence-gate-tests", [sys.executable, "-I", "-B", "scripts/test-evidence-gates.py"], ROOT),
        ("delivery-evidence-tests", [sys.executable, "-I", "-B", "scripts/test-delivery-evidence.py"], ROOT),
        ("historical-protocol", [sys.executable, "-I", "-B", "scripts/check-historical-evidence.py", "--output", str(output / "history")], ROOT),
    ]
    for module in PG_MODULES:
        checks.append(("vet-" + module, ["go", "vet", "-buildvcs=false", "./..."], ROOT / "conformance" / module))
    if args.argocd:
        checks.append(("argocd-health", [sys.executable, "-I", "-B", "conformance/gitopshealth/check.py",
                                        "--argocd", args.argocd], ROOT))
    if args.envtest_assets:
        (output / "negnu-snapshots").mkdir()
        checks.append(("negnu-envtest", ["go", "test", "-buildvcs=false", "-mod=readonly", "-race", "-tags=envtest",
                       "-count=1", "-timeout=120s", "-v", "-run", "^TestObservationEnvtest$", "."], ROOT / "cmd/negnu"))
        if args.argocd:
            checks.append(("negnu-argocd", [sys.executable, "-I", "-B", "conformance/gitopshealth/check-negnu.py",
                          "--argocd", args.argocd, "--snapshots", str(output / "negnu-snapshots")], ROOT))
        checks.append(("secureworkload-intake-envtest", ["go", "test", "-buildvcs=false", "-mod=readonly", "-race",
                       "-tags=envtest", "-count=1", "-timeout=120s", "-v", "-run", "^TestIntakeWatchEnvtest$", "."],
                       ROOT / "cmd/aprime-secureworkload-intake"))
        snapshots = output / "gitops-snapshots"
        replay = output / "status-replay"
        snapshots.mkdir()
        checks.append(("secureworkload-rehearsal", ["go", "test", "-buildvcs=false", "-mod=readonly", "-tags=rehearsal",
                      "-count=1", "-v", "-run", "^TestStatusRehearsalManifests$", "."], publisher))
        checks.append(("secureworkload-envtest", ["go", "test", "-buildvcs=false", "-mod=readonly", "-race",
                      "-tags=envtest", "-count=1", "-timeout=180s", "-v", "-run",
                      "^Test(SecureWorkloadStatus|RegisteredStatusCommand|PublicationReplayEvidence|IntakeObservations|StorePublication|RetainExistingDeployment)Envtest$", "."], publisher))
        checks.append(("status-replay-evidence", [sys.executable, "-I", "-B", "conformance/gitopshealth/check-status-replay.py",
                       str(replay / "capture"), "--verified", str(replay / "verified.json"),
                       "--api-group", "aprime.example.test", "--writer", "aprime-publish-one"], ROOT))
        checks.append(("retained-deployment-evidence", [sys.executable, "-I", "-B",
                       "conformance/gitopshealth/test-retained-deployment.py", str(output / "existing-deployment" / "capture")], ROOT))
        if args.argocd:
            checks.append(("argocd-envtest-health", [sys.executable, "-I", "-B", "conformance/gitopshealth/check.py",
                          "--argocd", args.argocd, "--snapshots", str(snapshots)], ROOT))
            checks.append(("argocd-issued-health", [sys.executable, "-I", "-B", "conformance/gitopshealth/check.py",
                          "--argocd", args.argocd, "--issued-snapshots", str(snapshots)], ROOT))
            checks.append(("argocd-retain-health", [sys.executable, "-I", "-B", "conformance/gitopshealth/check.py",
                          "--argocd", args.argocd, "--retain-snapshots", str(output / "store-publication" / "capture")], ROOT))
    if args.live_postgres:
        for module in PG_MODULES:
            checks.append(("live-" + module, [sys.executable, "-I", "-B", "conformance/" + module + "/run.py",
                                            "--output", str(output / module)], ROOT))
        checks.append(("live-postgres-receipts", [sys.executable, "-I", "-B",
                       "conformance/operationstore/postgresql/check-receipts.py", str(output)], ROOT))
    environment = os.environ.copy()
    for key, default in (("GOCACHE", "/tmp/diplom-go-cache"), ("GOMODCACHE", "/tmp/aprime-pg-modcache"),
                         ("GOPATH", "/tmp/aprime-pg-gopath")):
        environment.setdefault(key, default)
    report = {"profile": "current-aprime-v2", "accepted": False, "fresh_live_postgres": args.live_postgres,
              "independent_review": False, "checks": [], "sources_before": before}
    for name, command, cwd in checks:
        start = time.monotonic()
        record = {"name": name, "command": command, "cwd": str(cwd.relative_to(ROOT)), "accepted": False}
        check_env = environment
        if name == "secureworkload-rehearsal":
            local = {"APRIME_KUBECTL": str(args.envtest_assets.resolve() / "kubectl"), "APRIME_ARGOCD": args.argocd or ""}
            record["env"] = local
            check_env = {**environment, **local}
        elif name == "negnu-envtest":
            local = {"APRIME_ENVTEST_ASSETS": str(args.envtest_assets.resolve()),
                     "NEGNU_SNAPSHOTS": str(output / "negnu-snapshots")}
            record["env"] = local
            check_env = {**environment, **local}
        elif name == "secureworkload-intake-envtest":
            local = {"APRIME_ENVTEST_ASSETS": str(args.envtest_assets.resolve())}
            record["env"] = local
            check_env = {**environment, **local}
        elif name == "secureworkload-envtest":
            local = {"APRIME_ENVTEST_ASSETS": str(args.envtest_assets.resolve()),
                     "APRIME_GITOPS_SNAPSHOTS": str(snapshots),
                     "APRIME_STATUS_REPLAY_DIR": str(replay),
                     "APRIME_STORE_PUBLICATION_DIR": str(output / "store-publication"),
                     "APRIME_EXISTING_DEPLOYMENT_DIR": str(output / "existing-deployment"),
                     "APRIME_INTAKE_OBSERVATIONS": str(output / "intake-observations"),
                     "APRIME_STATUS_AUDIT": str(output / "secureworkload-command-audit.jsonl")}
            record["env"] = local
            check_env = {**environment, **local}
        try:
            run = subprocess.run(command, cwd=cwd, env=check_env, capture_output=True, text=True, timeout=240)
            (output / (name + ".stdout.txt")).write_text(run.stdout)
            (output / (name + ".stderr.txt")).write_text(run.stderr)
            record.update(exit_code=run.returncode, accepted=run.returncode == 0 and (name != "gofmt" or not run.stdout))
        except (OSError, subprocess.SubprocessError) as error:
            record["error"] = str(error)
        observed = sources()
        record["source_changes"] = sorted(path for path in before.keys() | observed.keys()
                                          if before.get(path) != observed.get(path))
        record["seconds"] = time.monotonic() - start
        report["checks"].append(record)
        print(json.dumps(record), flush=True)
    report["sources_after"] = sources()
    report["sources_unchanged"] = before == report["sources_after"] and not any(
        check["source_changes"] for check in report["checks"])
    history = output / "history/report.json"
    if history.is_file():
        report["historical_full_original_audits_reproduced"] = json.loads(history.read_text())["full_original_audits_reproduced"]
    report["accepted"] = report["sources_unchanged"] and all(check["accepted"] for check in report["checks"])
    (output / "checks.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if report["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
