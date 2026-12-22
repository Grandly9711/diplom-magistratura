#!/usr/bin/env python3
"""Run source, dependency or local manifest scanners and retain their original reports."""

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import sys
from urllib.parse import quote


go_modules = runpy.run_path(str(Path(__file__).with_name("go_modules.py")))["go_modules"]
kubernetes = runpy.run_path(str(Path(__file__).with_name("kubernetes_inputs.py")))


@dataclass
class Scan:
    """Describe one scanner invocation before any process is launched. cwd and argv
    select its module or manifest scope. tools, inputs and the optional database
    declare its prerequisites. stdout and report identify separate evidence when a
    scanner writes its native report to a file.
    """

    name: str
    cwd: Path
    argv: list
    tools: tuple
    inputs: tuple
    stdout: str
    report: str
    database: Path = None


def build_plan(profile, repo, output, go_db=None, rust_db=None, kubescape_artifacts=None):
    """Build local scanner jobs for the selected Go modules, Rust lockfile or Kubernetes
    inputs.

    Carry through explicit vulnerability databases or Kubescape artifacts when supplied.
    The returned descriptions let the caller inspect prerequisites and retain the
    scanner's own output.
    """
    jobs = []
    if profile in ("all", "go"):
        modules = go_modules(repo)
        names = Counter(module.name for module in modules if module != repo)
        for module in modules:
            label = "root"
            if module != repo:
                label = module.name if names[module.name] == 1 and module.name != "root" else str(module.relative_to(repo))
            name = "go-" + quote(label, safe="")
            flags = ["-db", go_db.as_uri()] if go_db else []
            if module != repo:
                flags.append("-test")
            report = name + ".txt"
            jobs.append(Scan(name, module, ["govulncheck", *flags, "./..."],
                             ("go", "govulncheck"), (module / "go.mod",), report, report, go_db))
    if profile in ("all", "rust"):
        lock = repo / "scripts/security/testdata/spki-lab/Cargo.lock"
        flags = ["--db", str(rust_db), "--no-fetch"] if rust_db else []
        jobs.append(Scan("rust", output, ["cargo", "audit", *flags, "--file", str(lock), "--json"],
                         ("cargo", "cargo-audit"), (lock,), "rust.json", "rust.json", rust_db))
    if profile in ("all", "k8s"):
        manifests = repo / "k8s"
        flags = ["--use-artifacts-from", str(kubescape_artifacts)] if kubescape_artifacts else []
        tools = ("kubescape", "kubectl") if (manifests / "argocd").is_dir() else ("kubescape",)
        jobs.append(Scan("k8s", repo, ["kubescape", "scan", "framework", "nsa", str(output / "manifests"),
                                      "--keep-local", "--cache-dir", str(output / "kubescape-cache"),
                                      *flags, "--verbose", "--format", "json",
                                      "--output", str(output / "kubescape.json")],
                         tools, (manifests,), "k8s.stdout.txt", "kubescape.json", kubescape_artifacts))
    return jobs


def blockers(job):
    """List missing executables, scan inputs or database artifacts for this job.

    A nonempty list explains why the wrapper cannot produce a scanner result.
    """
    missing = [f"executable not found: {tool}" for tool in job.tools if not shutil.which(tool)]
    if job.database and not job.database.is_dir():
        missing.append(f"local database or policy directory not available: {job.database}")
    for path in job.inputs:
        if job.name == "k8s":
            if not path.is_dir() or not any(f.is_file() and f.suffix.lower() in (".yaml", ".yml", ".json")
                                            for f in path.rglob("*")):
                missing.append(f"no manifest files: {path}")
        elif not path.is_file():
            missing.append(f"missing input: {path}")
    return missing


def kubescape_result(data, stderr, expect_gitops):
    """Reconcile native results and counters before assigning the wrapper's exit status."""
    results = data.get("results")
    if not isinstance(results, list) or not results:
        raise ValueError("Kubescape returned no resource results")
    counters = data.get("summaryDetails", {}).get("ResourceCounters", {})
    keys = ("passedResources", "failedResources", "skippedResources", "excludedResources")
    if any(type(counters.get(k)) != int or counters[k] < 0 for k in keys):
        raise ValueError("Kubescape report has invalid resource counters")
    failed = 0
    for resource in results:
        controls = resource["controls"]
        if not resource["resourceID"] or not isinstance(controls, list):
            raise ValueError("invalid Kubescape resource result")
        failed += any(c["status"]["status"] == "failed" for c in controls)
    if failed != counters["failedResources"] or sum(counters[k] for k in keys) != len(results):
        raise ValueError("Kubescape resource counters disagree with the results")
    if counters["skippedResources"] or counters["excludedResources"]:
        raise ValueError("Kubescape skipped or excluded resources")
    if expect_gitops:
        kubernetes["verify_gitops_results"](data, {r["resourceID"] for r in results})
    for line in stderr.splitlines():
        if "skipping nested kustomize" in line.lower() or "rendering yaml from kustomize failed" in line.lower():
            raise ValueError("Kubescape reported an incomplete Kustomize render")
    return {"resource_results": len(results), "failed_resources": failed,
            "status": "FINDINGS" if failed else "REPORTED"}


def run_scan(job, output):
    """Run one prepared scanner job and retain its stdout, stderr and available native
    report.

    Check the tool-specific output shape and exit status before summarizing. Missing
    prerequisites, failed execution and reported findings remain distinguishable in the
    summary.
    """
    row = {"name": job.name, "cwd": str(job.cwd), "command": job.argv, "exit_code": None}
    if job.database:
        row["local_database"] = str(job.database)
    reasons = blockers(job)
    if reasons:
        return {**row, "status": "NOT_RUN", "reasons": reasons}

    env = os.environ.copy()
    if job.name.startswith("go-"):
        env["GOWORK"] = "off"
    if job.name == "k8s":
        env["KUBECONFIG"] = os.devnull
        env.pop("KUBERNETES_SERVICE_HOST", None)
        env.pop("KUBERNETES_SERVICE_PORT", None)
        env.pop("OTEL_EXPORTER_OTLP_ENDPOINT", None)

    stderr = job.name + ".stderr.txt"
    row.update(stdout=job.stdout, stderr=stderr)
    try:
        if job.name == "k8s":
            kubernetes["render_manifests"](job.cwd, output, env)
            row["manifest_inputs"] = "manifest-inputs.json"
        with (output / job.stdout).open("xb") as log, (output / stderr).open("xb") as err:
            proc = subprocess.run(job.argv, cwd=job.cwd, env=env, stdin=subprocess.DEVNULL,
                                  stdout=log, stderr=err, check=False)
        row["exit_code"] = proc.returncode
        report = output / job.report
        if report.is_file():
            row["report"] = job.report
        if not report.is_file() or not report.stat().st_size:
            raise ValueError("scanner produced no report or an empty report; see stderr")
        if report.suffix == ".json":
            with report.open(encoding="utf-8") as stream:
                data = json.load(stream)
            if not isinstance(data, dict):
                raise ValueError("expected a JSON report object")
            if job.name == "rust" and not (isinstance(data.get("vulnerabilities"), dict)
                                           and isinstance(data["vulnerabilities"].get("list"), list)):
                raise ValueError("cargo-audit report has no list of vulnerabilities")
            if job.name == "k8s":
                if proc.returncode:
                    raise ValueError("Kubescape failed to complete; see stderr")
                return {**row, **kubescape_result(data, (output / stderr).read_text(errors="replace"),
                                                  (job.cwd / "k8s/argocd").is_dir())}
        elif not report.read_bytes().strip():
            raise ValueError("scanner produced a blank report")
        if job.name.startswith("go-") and proc.returncode not in (0, 3):
            raise ValueError("govulncheck failed to complete; see stderr")
        return {**row, "status": "NONZERO" if proc.returncode else "REPORTED"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return {**row, "status": "ERROR", "reasons": [str(exc)]}


def write_summary(output, summary):
    """Publish the latest scan summary by replacing it with a completed JSON file from
    the same output directory.

    Readers can inspect which jobs have finished after an interrupted batch.
    """
    tmp = output / "summary.json.tmp"
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(output / "summary.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=("go", "rust", "k8s", "all"))
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2],
                        help="NeGNU SHUE checkout (default: the repository containing this script)")
    parser.add_argument("--output", type=Path, help="new report directory outside sources, e.g. tmp/scan-01")
    parser.add_argument("--plan", action="store_true", help="print commands and missing prerequisites")
    parser.add_argument("--go-db", type=Path, default=os.getenv("APRIME_GO_VULN_DB"),
                        help="unpacked local Go vulnerability database (APRIME_GO_VULN_DB)")
    parser.add_argument("--rust-db", type=Path, default=os.getenv("APRIME_RUSTSEC_DB"),
                        help="local RustSec database checkout (APRIME_RUSTSEC_DB), disables fetching")
    parser.add_argument("--kubescape-artifacts", type=Path, default=os.getenv("APRIME_KUBESCAPE_ARTIFACTS"),
                        help="local Kubescape policy directory (APRIME_KUBESCAPE_ARTIFACTS)")
    args = parser.parse_args()
    repo = args.repo.resolve()
    if not (repo / "go.mod").is_file():
        parser.error(f"missing root go.mod in {repo}. Select the NeGNU SHUE checkout with --repo")
    if not args.plan and not args.output:
        parser.error("a scan needs a fresh --output directory")
    output = args.output.resolve() if args.output else Path("<output>")
    databases = [p.resolve() if p else None for p in (args.go_db, args.rust_db, args.kubescape_artifacts)]
    jobs = build_plan(args.profile, repo, output, *databases)
    if args.plan:
        for job in jobs:
            if job.name == "k8s":
                print(f"k8s sources: {repo / 'k8s'}")
                if (repo / "k8s/argocd").is_dir():
                    for entry in kubernetes["RENDERS"].values():
                        print(f"  kubectl kustomize {entry}")
            print(f"{job.name} [{job.cwd}] {shlex.join(job.argv)}")
            for reason in blockers(job):
                print(f"  {reason}")
        return 0
    if output.is_relative_to(repo) and (repo / "tmp" not in output.parents):
        parser.error("put reports under tmp/ or outside the checkout")
    try:
        output.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        parser.error(f"cannot create new output directory {output}: {exc}")

    summary = {"profile": args.profile, "complete": False, "scans": []}
    write_summary(output, summary)
    for job in jobs:
        row = run_scan(job, output)
        summary["scans"].append(row)
        write_summary(output, summary)
        print(f"{row['name']}: {row['status']}")
    summary["complete"] = True
    write_summary(output, summary)
    statuses = {row["status"] for row in summary["scans"]}
    if statuses & {"NOT_RUN", "ERROR"}:
        return 2
    return 1 if statuses & {"NONZERO", "FINDINGS"} else 0


if __name__ == "__main__":
    sys.exit(main())
