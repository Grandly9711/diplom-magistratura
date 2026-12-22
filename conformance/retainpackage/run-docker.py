#!/usr/bin/env python3
"""Build the frozen Retain CLI and verify its two-replica manifests locally. Reports contain no executable or credentials."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
TOOLS = "/project/conformance/retainpackage"
GO = "golang@sha256:5b84eb2e384a72edcde80ff00651b4236c44313cee5df7246c53d0d030aa8f5e"


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, **kwargs)


def inspect(ref):
    p = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", ref], capture_output=True, text=True)
    if p.returncode and "no such" in p.stderr.lower():
        return None
    p.check_returncode()
    return p.stdout.strip()


def local(path):
    path = Path(path).resolve(strict=True)
    if not path.is_relative_to(ROOT):
        raise ValueError("expected an input in the project directory")
    return path


def mount(path, target, writable=False):
    return ["--mount", f"type=bind,src={path},dst={target}" + ("" if writable else ",readonly")]


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def load_runtime(cid, tag, out):
    cmd = ["docker", "exec", cid, "python3", "-I", "-B", TOOLS + "/layout.py", "/tmp/retain-oci", "--docker-tag", tag]
    with (out / "load.txt").open("x") as log, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log) as stream:
        try:
            docker("image", "load", stdin=stream.stdout, stdout=log, stderr=log, timeout=180)
        finally:
            stream.stdout.close()
        if stream.wait(timeout=30):
            raise RuntimeError("OCI archive stream failed")


def entrypoint(tag, label, out):
    options = ["--rm", "--pull=never", "--platform=linux/amd64", "--network=none", "--read-only", "--cap-drop=ALL",
               "--security-opt=no-new-privileges", "--label", label]
    template = ROOT / "k8s/argocd/retain-pair/profile.template.json"
    cases = [("usage", [], [], 2, "usage: aprime-secureworkload-retain watch PROFILE.json"),
             ("missing", [], ["watch", "/missing"], 1, "Retain profile rejected"),
             ("template", mount(template, "/profile.json"), ["watch", "/profile.json"], 1, "expected a numeric enrolled endpoint")]
    rows = []
    for name, mounts, args, expected, message in cases:
        p = subprocess.run(["docker", "run", *options, *mounts, tag, *args], capture_output=True, text=True, timeout=30)
        rows.append(dict(case=name, args=args, exit_code=p.returncode, stdout=p.stdout, stderr=p.stderr))
        save(out / "entrypoint.json", rows)
        if (p.returncode, p.stdout, p.stderr.strip()) != (expected, "", message):
            raise ValueError(name + " returned an unexpected exit or message")


def release(label, tag, expected, acquired, before, out):
    """Release only resources identified by this invocation and record residual Docker state even after a failure."""
    errors = []
    def containers():
        return docker("ps", "-aq", "--filter", "label=" + label, capture_output=True, text=True).stdout.splitlines()

    for cid in containers():
        p = subprocess.run(["docker", "stop", "--time=2", cid], capture_output=True, text=True)
        if p.returncode and cid in containers():
            errors.append(p.stderr.strip())
    for ref, owned_id in ((tag, expected), (GO, acquired)):
        if owned_id and inspect(ref) == owned_id:
            p = subprocess.run(["docker", "image", "rm", ref], capture_output=True, text=True)
            if p.returncode:
                errors.append(p.stderr.strip())
    after, runtime, remaining = inspect(GO), inspect(tag), containers()
    save(out / "cleanup.json", dict(builder_before=before, builder_after=after, runtime_after=runtime,
                                    remaining=remaining, errors=errors))
    if errors or after != before or runtime or remaining:
        raise RuntimeError("Docker cleanup differs from the initial inventory; see cleanup.json")


def run(out, archive, kubectl_file=None):
    run_id = uuid4().hex
    name = "aprime-retain-build-" + run_id
    tag = "aprime-retain-" + run_id + ":local"
    label = "aprime.fixture=retain-package-" + run_id
    builder_before = inspect(GO)
    if inspect(tag) is not None:
        raise ValueError("temporary runtime image tag is in use")
    acquired = None
    expected = None
    cache = ROOT / "tmp/aprime-go-modcache/cache/download"
    inputs = []
    if cache.is_dir():
        inputs += mount(local(cache), "/cache/download")
    for path, target in ((archive, "/assets/envtest.tar.gz"), (kubectl_file, "/assets/kubectl")):
        if path:
            source = local(path)
            if not source.is_file():
                raise ValueError(f"expected a tool input file at {source}")
            inputs += mount(source, target)
    try:
        if builder_before is None:
            docker("pull", "--platform", "linux/amd64", GO, stdout=subprocess.DEVNULL)
            acquired = inspect(GO)
        args = ["--rm", "--pull=never", "--platform=linux/amd64", "--init", "-d", "--name", name, "--label", label,
                "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--network=bridge",
                "--user", f"{os.getuid()}:{os.getgid()}", "--workdir=/project", *mount(ROOT, "/project"),
                "--tmpfs", "/project/tmp:rw,nosuid,nodev,mode=1777", "--tmpfs", "/tmp:rw,exec,nosuid,nodev,mode=1777",
                *mount(out, "/reports", writable=True), *inputs]
        env = ("GOTOOLCHAIN=local", "GOENV=off", "GOWORK=off", "GOTELEMETRY=off", "GOPROXY=off",
               "GOCACHE=/tmp/gocache", "GOMODCACHE=/tmp/modules", "GOPATH=/tmp/go", "GOMAXPROCS=6", "KUBECONFIG=/dev/null")
        for v in env:
            args += ["--env", v]
        cid = docker("run", *args, GO, "sleep", "3600", capture_output=True, text=True).stdout.strip()
        proxy = "file:///cache/download|https://proxy.golang.org" if cache.is_dir() else "https://proxy.golang.org"
        with (out / "prepare.txt").open("x") as log:
            docker("exec", "--env", "GOPROXY=" + proxy, cid, "sh", TOOLS + "/prepare.sh", stdout=log, stderr=log, timeout=900)
        docker("network", "disconnect", "bridge", cid)
        nets = json.loads(docker("inspect", "--format", "{{json .NetworkSettings.Networks}}", cid, capture_output=True, text=True).stdout)
        if nets:
            raise RuntimeError("builder still has a network attachment")
        with (out / "verification.txt").open("x") as log:
            docker("exec", cid, "sh", TOOLS + "/check.sh", stdout=log, stderr=log, timeout=900)
        expected = json.loads((out / "image.json").read_bytes())["config"]
        load_runtime(cid, tag, out)
        if inspect(tag) != expected:
            raise RuntimeError("Docker image ID differs from the verified OCI configuration")
        entrypoint(tag, label, out)
    finally:
        release(label, tag, expected, acquired, builder_before, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="new directory under the project's tmp/")
    parser.add_argument("--envtest-archive", default=os.environ.get("APRIME_GITOPS_ENVTEST_ARCHIVE"),
                        help="project-local envtest archive with a cached kubectl")
    parser.add_argument("--kubectl-file", default=os.environ.get("APRIME_GITOPS_KUBECTL_FILE"),
                        help="project-local copy of the pinned Linux/amd64 kubectl")
    args = parser.parse_args()
    scratch = ROOT / "tmp"
    scratch.mkdir(exist_ok=True)
    if scratch.resolve() != scratch:
        parser.error("project tmp must be a directory inside the checkout")
    if args.output:
        destination = args.output.resolve()
        if not destination.is_relative_to(scratch) or destination == scratch:
            parser.error("--output must be a new directory under the project's tmp/")
        destination.mkdir(parents=True, exist_ok=False)
    else:
        destination = Path(tempfile.mkdtemp(prefix="retain-pair-", dir=scratch))
    def terminate(_sig, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, terminate)
    print("Reports:", destination, flush=True)
    # Runs from this checkout share the builder image and its initial inventory.
    directory = os.open(scratch, os.O_DIRECTORY | os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        run(destination, args.envtest_archive, args.kubectl_file)
    finally:
        os.close(directory)
    print((destination / "replicas.json").read_text(), end="")
