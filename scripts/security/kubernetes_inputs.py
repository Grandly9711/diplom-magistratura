"""Prepare the installable NeGNU SHUE manifests for an offline Kubescape file scan."""

import json
from pathlib import Path
import shutil
import subprocess


# The health Component merges into its parent's existing argocd-cm.
RENDERS = {
    "argocd-settings": "conformance/gitopshealth/testdata/argocd-settings",
    "status-platform": "k8s/argocd/status-rehearsal/platform",
    "status-workload": "k8s/argocd/status-rehearsal/workload",
    "retain-pair": "k8s/argocd/retain-pair",
}
KUSTOMIZATIONS = {"Kustomization", "kustomization.yaml", "kustomization.yml"}
INCLUDED_DIRS = {"argocd", "argocd/retain-pair/a", "argocd/retain-pair/b",
                 "argocd/retain-pair/base", "argocd/lifecycle-finalizer"}
INCLUDED_FILES = {"argocd/lifecycle-finalizer/policy.yaml", "argocd/retain-pair/access.yaml",
                  "argocd/retain-pair/network-policy.yaml", "argocd/retain-pair/base/deployment.yaml",
                  "argocd/status-rehearsal/platform/access.yaml", "argocd/status-rehearsal/workload/release.yaml"}


def verify_gitops_results(data, result_ids):
    """Require native results for the merged Argo settings and the installed Retain pair."""
    expected = {("ConfigMap", "argocd", "argocd-cm"), ("NetworkPolicy", "test-ns", "aprime-retain"),
                ("Deployment", "test-ns", "aprime-retain-a"), ("Deployment", "test-ns", "aprime-retain-b")}
    observed = set()
    for resource in data["resources"]:
        if resource["resourceID"] in result_ids:
            obj = resource["object"]
            # Kubescape also emits RBAC relationship records without Kubernetes metadata.
            meta = obj.get("metadata", {})
            observed.add((obj["kind"], meta.get("namespace"), meta.get("name")))
    missing = sorted(expected - observed)
    if missing:
        raise ValueError("missing Kubescape results for " + ", ".join("/".join(key) for key in missing))


def render_manifests(repo, output, env):
    """Render each installation in context and retain the exact input files sent to the scanner."""
    source = repo / "k8s"
    target = output / "manifests"
    target.mkdir()
    inventory = {"renders": [], "files": []}
    if (source / "argocd").is_dir():
        for name, entry in RENDERS.items():
            destination = target / (name + ".yaml")
            cmd = ["kubectl", "kustomize", entry]
            log = output / (name + ".stderr.txt")
            with destination.open("xb") as result, log.open("xb") as errors:
                proc = subprocess.run(cmd, cwd=repo, env=env, stdin=subprocess.DEVNULL, stdout=result, stderr=errors)
            if proc.returncode or not destination.read_bytes().strip():
                raise ValueError(f"could not render {entry} (exit {proc.returncode}), see {log.name}")
            inventory["renders"].append({"command": cmd, "input": entry, "output": destination.name, "stderr": log.name})

    rendered_dirs = INCLUDED_DIRS | {str(Path(entry).relative_to("k8s")) for entry in RENDERS.values()
                                     if entry.startswith("k8s/")}
    for file in sorted(p for p in source.rglob("*") if p.is_file()):
        relative = file.relative_to(source)
        if file.name in KUSTOMIZATIONS:
            if str(relative.parent) not in rendered_dirs:
                raise ValueError(f"no scan entry point registered for {relative}")
            continue
        if file.suffix.lower() not in (".yaml", ".yml", ".json"):
            continue
        if str(relative) in INCLUDED_FILES or str(relative) == "argocd/retain-pair/profile.template.json":
            continue
        if str(relative.parent) in rendered_dirs:
            raise ValueError(f"classify {relative} as rendered or standalone before scanning")
        destination = target / "files" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, destination)
        inventory["files"].append(str(relative))
    if not any(inventory.values()):
        raise ValueError("no Kubernetes scan inputs")
    (output / "manifest-inputs.json").write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
