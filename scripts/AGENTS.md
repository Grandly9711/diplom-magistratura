# Scripts Context

This directory contains Bash helpers used for local validation and minikube/Jenkins workflows.

It also contains Python 3.12+ A′ gates. `check-aprime.py` checks current Go
sources and delegates to `check-historical-evidence.py` for revision-pinned
stored protocol evidence. `test-historical-evidence.py` tests that verifier's
integrity policy. These scripts never rewrite old packets or claim a fresh
runtime/independent review from stored logs. Docker is used only by the existing
owned runners when `--live-postgres` is supplied to the current gate.

## Scripts

- `check-pipeline-on-project.sh`: builds/uses `pipeline-tool`, generates pipelines for a target project, optionally runs smoke checks, and can deploy/check minikube services.
- `realtime-service-watch.sh`: prints Kubernetes service health snapshots and can fail CI on degraded services.
- `minikube-service-integration.sh`: runs in-cluster HTTP checks against services using a curl runner pod.
- `k3s-test-server-setup.sh`: provisions a fresh Ubuntu/Debian VPS for k3s testing — installs k3s/Go/helm/kompose/kubescape, builds `pipeline-tool`, deploys the lightweight example-voting-app, and runs `test-pipeline --run-kubernetes`. Needs root; KVM (not OpenVZ).
- `k3s-demo-tests.sh`: full feature walkthrough of `pipeline-tool` on k3s against example-voting-app, split into sections 1-8 (unit tests, analyze, generate, static checks, cluster state, live checks, resilience+smoke, security scans). Run after `k3s-test-server-setup.sh`.

## Change Guidance

- Keep scripts POSIX-adjacent Bash with `set -euo pipefail`.
- Keep usage text current when adding flags or environment variables.
- Be careful with cleanup paths and Kubernetes resource names; many callers use these scripts from Jenkins.
- Quote variables that may contain paths, service names, or comma-separated option values.
