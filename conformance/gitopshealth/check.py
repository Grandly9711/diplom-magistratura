#!/usr/bin/env python3
"""Exercise SecureWorkload health through the Argo CD CLI using local object snapshots."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
GROUP = "aprime.example.test"
DIGEST = "sha256:" + "a" * 64


def condition(kind, value="True", generation=2):
    return {"type": kind, "status": value, "observedGeneration": generation}


def cases():
    verified = condition("Verified")
    current = {"observedGeneration": 2, "conditions": [verified], "attestation": {"digest": DIGEST}}
    # Only the observed generation, conditions and attestation may affect health.
    yield "verified_with_digest", current, "Healthy"
    yield "no_status", None, "Progressing"
    yield "accepted", {**current, "conditions": [condition("Accepted")]}, "Progressing"
    yield "unknown_outcome", {**current, "conditions": [condition("Verified", "Unknown")]}, "Progressing"
    yield "stale_status", {**current, "observedGeneration": 1}, "Progressing"
    yield "stale_verified", {**current, "conditions": [condition("Verified", generation=1)]}, "Progressing"
    yield "unknown_generation", {**current, "observedGeneration": "2"}, "Progressing"
    yield "missing_digest", {**current, "attestation": {"ref": "fixture"}}, "Progressing"
    yield "empty_digest", {**current, "attestation": {"digest": ""}}, "Progressing"
    yield "wrong_digest_type", {**current, "attestation": {"digest": 17}}, "Progressing"
    yield "in_progress", {**current, "conditions": [verified, condition("Progressing")]}, "Progressing"
    yield "duplicate_verified", {**current, "conditions": [verified, verified]}, "Progressing"
    yield "old_rejection", {**current, "conditions": [condition("Rejected", generation=1), verified]}, "Healthy"
    yield "attention", {**current, "conditions": [condition("AttentionRequired")]}, "Degraded"
    yield "rejected_after_verified", {**current, "conditions": [verified, condition("Rejected")]}, "Degraded"
    yield "attention_before_verified", {**current, "conditions": [condition("AttentionRequired"), verified]}, "Degraded"
    yield "deleting", current, "Progressing"
    yield "deleting_without_status", None, "Progressing"
    yield "deleting_attention", {**current, "conditions": [condition("AttentionRequired")]}, "Progressing"


def objects(snapshots, issued=False, retain=False):
    if snapshots is not None:
        expected = {"before_publication": "Progressing", "verified_current": "Healthy",
                    "stale_generation": "Progressing", "current_attention": "Degraded", "new_uid": "Progressing"}
        if issued:
            expected = {"signed_before": "Progressing", "signed_verified": "Healthy",
                        "signed_stale": "Progressing", "signed_recreated": "Progressing"}
        if retain:
            expected = {"after-first": "Healthy", "after-terminating": "Progressing", "after-replacement": "Progressing"}
        for name, health in expected.items():
            obj = json.loads((snapshots / (name + ".json")).read_text())
            if (obj.get("apiVersion"), obj.get("kind")) != (GROUP + "/v1alpha1", "SecureWorkload"):
                raise ValueError(f"{name}: unexpected resource type")
            yield name, obj, health
            if retain and name in ("after-first", "after-terminating"):
                yield "constant-" + name, obj, health
        return
    for name, status, health in cases():
        obj = {"apiVersion": GROUP + "/v1alpha1", "kind": "SecureWorkload",
               "metadata": {"name": "release", "namespace": "test", "generation": 2}}
        if status is not None:
            obj["status"] = status
        if name.startswith("deleting"):
            obj["metadata"]["deletionTimestamp"] = "2026-01-01T00:00:00Z"
        yield name, obj, health


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--argocd", default="argocd", help="path to the Argo CD CLI")
    parser.add_argument("--argocd-cm", type=Path, help="use this locally rendered Argo CD ConfigMap for every case")
    saved = parser.add_mutually_exclusive_group()
    saved.add_argument("--snapshots", type=Path, help="check the five transport and replay objects saved by envtest")
    saved.add_argument("--issued-snapshots", type=Path, help="check the four objects from the archived signing receipt case")
    saved.add_argument("--retain-snapshots", type=Path, help="check the published, terminating and recreated CRs from the publisher audit")
    args = parser.parse_args()
    if args.argocd_cm and not args.argocd_cm.is_file():
        parser.error(f"rendered ConfigMap unavailable: {args.argocd_cm}")
    snapshots = args.retain_snapshots or args.issued_snapshots or args.snapshots
    binary = shutil.which(args.argocd)
    if not binary:
        parser.error(f"Argo CD CLI unavailable: {args.argocd}")
    binary = str(Path(binary).resolve())
    failed = False
    scratch = ROOT / "tmp"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="gitops-health-", dir=scratch) as directory:
        work = Path(directory)
        env = {key: os.environ[key] for key in ("HOME", "USERPROFILE") if key in os.environ}
        env.update(PATH=os.defpath, TMPDIR=directory, ARGOCD_CONFIG_DIR=directory, XDG_CONFIG_HOME=directory,
                   KUBECONFIG=str(work / "empty-kubeconfig"))
        (work / "empty-kubeconfig").write_text(json.dumps({"apiVersion": "v1", "kind": "Config"}))
        if args.argocd_cm:
            shutil.copyfile(args.argocd_cm, work / "argocd-cm")
        else:
            health = (ROOT / "k8s/argocd/secureworkload-health.lua").read_text()
            (work / "argocd-cm").write_text(json.dumps({"apiVersion": "v1", "kind": "ConfigMap",
                "metadata": {"name": "argocd-cm", "namespace": "argocd"},
                "data": {f"resource.customizations.health.{GROUP}_SecureWorkload": health}}))
        (work / "argocd-secret").write_text(json.dumps({"apiVersion": "v1", "kind": "Secret",
            "metadata": {"name": "argocd-secret", "namespace": "argocd"}, "data": {}}))
        if args.retain_snapshots:
            (work / "constant-cm").write_text(json.dumps({"apiVersion": "v1", "kind": "ConfigMap",
                "metadata": {"name": "argocd-cm", "namespace": "argocd"},
                "data": {f"resource.customizations.health.{GROUP}_SecureWorkload":
                         'return {status = "Healthy", message = "constant control"}'}}))
        for name, obj, expected in objects(snapshots, issued=bool(args.issued_snapshots), retain=bool(args.retain_snapshots)):
            (work / "resource.json").write_text(json.dumps(obj))
            cm = "constant-cm" if name.startswith("constant-") else "argocd-cm"
            check = subprocess.run([binary, "admin", "settings", "resource-overrides", "health", "resource.json",
                                    "--argocd-cm-path", cm, "--argocd-secret-path", "argocd-secret"],
                                   cwd=work, env=env, text=True, capture_output=True, timeout=20)
            observed = [line.removeprefix("STATUS: ") for line in check.stdout.splitlines() if line.startswith("STATUS: ")]
            passed = check.returncode == 0 and observed == [expected]
            messages = [line.removeprefix("MESSAGE: ") for line in check.stdout.splitlines() if line.startswith("MESSAGE: ")]
            if name in ("signed_verified", "after-first"):
                expected_message = obj["status"]["conditions"][0]["message"]
                passed = passed and bool(expected_message) and messages == [expected_message]
            elif name == "constant-after-first":
                passed = passed and messages == ["constant control"]
            elif name.startswith("deleting") or name.endswith("after-terminating"):
                message = "Pending deletion"
                if obj["metadata"].get("finalizers"):
                    message += "; blocked by finalizers: " + ", ".join(obj["metadata"]["finalizers"])
                passed = passed and bool(obj["metadata"].get("deletionTimestamp")) and messages == [message]
            row = {"case": name, "expected": expected, "observed": observed, "messages": messages, "exit": check.returncode, "pass": passed}
            if args.retain_snapshots:
                row["health_rule"] = "constant" if cm == "constant-cm" else "project"
            if snapshots is not None:
                row.update(uid=obj["metadata"]["uid"], resourceVersion=obj["metadata"]["resourceVersion"],
                           generation=obj["metadata"]["generation"], observedGeneration=obj.get("status", {}).get("observedGeneration"))
            if not passed:
                row["diagnostic"] = (check.stderr or check.stdout).strip()
                failed = True
            print(json.dumps(row), flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
