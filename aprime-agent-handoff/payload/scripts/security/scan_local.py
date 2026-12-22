#!/usr/bin/env python3
"""Run source, dependency or local manifest scanners and retain their original reports."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys


@dataclass
class Scan:
    name: str
    cwd: Path
    argv: list
    tools: tuple
    inputs: tuple
    stdout: str
    report: str


def build_plan(profile, repo, output):
    jobs = []
    if profile in ("all", "go"):
        modules = [repo / "go.mod", *sorted((repo / "conformance").glob("*/go.mod"))]
        for module in modules:
            root_module = module.parent == repo
            name = "go-root" if root_module else "go-" + module.parent.name
            flags = [] if root_module else ["-test"]
            report = name + ".txt"
            jobs.append(Scan(name, module.parent, ["govulncheck", *flags, "./..."],
                             ("go", "govulncheck"), (module,), report, report))
    if profile in ("all", "rust"):
        lock = repo / "scripts/security/testdata/spki-lab/Cargo.lock"
        jobs.append(Scan("rust", output, ["cargo", "audit", "--file", str(lock), "--json"],
                         ("cargo", "cargo-audit"), (lock,), "rust.json", "rust.json"))
    if profile in ("all", "k8s"):
        manifests = repo / "k8s"
        jobs.append(Scan("k8s", repo, ["kubescape", "scan", "framework", "nsa", str(manifests),
                                      "--keep-local", "--format", "json",
                                      "--output", str(output / "kubescape.json")],
                         ("kubescape",), (manifests,), "k8s.stdout.txt", "kubescape.json"))
    return jobs


def blockers(job):
    missing = [f"executable not found: {tool}" for tool in job.tools if not shutil.which(tool)]
    for path in job.inputs:
        if job.name == "k8s":
            if not path.is_dir() or not any(f.is_file() and f.suffix.lower() in (".yaml", ".yml", ".json")
                                            for f in path.rglob("*")):
                missing.append(f"no manifest files: {path}")
        elif not path.is_file():
            missing.append(f"missing input: {path}")
    return missing


def run_scan(job, output):
    row = {"name": job.name, "cwd": str(job.cwd), "command": job.argv, "exit_code": None}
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

    stderr = job.name + ".stderr.txt"
    row.update(stdout=job.stdout, stderr=stderr)
    try:
        with (output / job.stdout).open("xb") as log, (output / stderr).open("xb") as err:
            proc = subprocess.run(job.argv, cwd=job.cwd, env=env, stdin=subprocess.DEVNULL,
                                  stdout=log, stderr=err, check=False)
        row["exit_code"] = proc.returncode
        report = output / job.report
        if report.is_file():
            row["report"] = job.report
        if proc.returncode:
            return {**row, "status": "NONZERO"}
        if not report.is_file() or not report.stat().st_size:
            raise ValueError("scanner returned 0 without its expected report")
        if report.suffix == ".json":
            with report.open(encoding="utf-8") as stream:
                if not isinstance(json.load(stream), dict):
                    raise ValueError("expected a JSON report object")
        return {**row, "status": "REPORTED"}
    except (OSError, ValueError) as exc:
        return {**row, "status": "ERROR", "reasons": [str(exc)]}


def write_summary(output, summary):
    tmp = output / "summary.json.tmp"
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(output / "summary.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=("go", "rust", "k8s", "all"))
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2],
                        help="A′ checkout (default: the repository containing this script)")
    parser.add_argument("--output", type=Path, help="new report directory outside sources, e.g. tmp/scan-01")
    parser.add_argument("--plan", action="store_true", help="print commands and missing prerequisites")
    args = parser.parse_args()
    repo = args.repo.resolve()
    if not (repo / "go.mod").is_file():
        parser.error(f"missing root go.mod in {repo}. Select the A′ checkout with --repo")
    if not args.plan and not args.output:
        parser.error("a scan needs a fresh --output directory")
    output = args.output.resolve() if args.output else Path("<output>")
    jobs = build_plan(args.profile, repo, output)
    if args.plan:
        for job in jobs:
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
    return 1 if "NONZERO" in statuses else 0


if __name__ == "__main__":
    sys.exit(main())
