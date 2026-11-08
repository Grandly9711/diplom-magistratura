# Scripts Context

This directory contains Bash helpers used for local validation and minikube/Jenkins workflows.

It also contains Python 3.12+ A′ gates. `check-aprime.py` checks current Go
sources and delegates to `check-historical-evidence.py` for revision-pinned
stored protocol evidence. `test-historical-evidence.py` tests that verifier's
integrity policy. These scripts never rewrite old packets or claim a fresh
runtime/independent review from stored logs. Docker is used only by the existing
owned runners when `--live-postgres` is supplied to the current gate.

The `current-aprime-v2` source inventory includes `cmd/`, root Go files and
module/workspace manifests, and every file in the declared source/test trees
(including JSON, schemas, digests and extensionless assets). Git internals and
generated Python bytecode are excluded. Reports must be outside those trees.
Each command records observed drift; restoration by a later command cannot
erase it. This is boundary sampling, not an immutable checkout or proof against
changes made and restored entirely inside one command.

Use `python3 -I -B scripts/check-delivery-evidence.py` for current acceptance of
the preserved 8 November delivery packet. It adds raw Go failure/lifecycle
checks to the Git-pinned historical verifier. The verifier and manifest inside
the old packet remain historical; do not edit or rehash them to add this policy.
`test-evidence-gates.py` and `test-delivery-evidence.py` test these policies on
disposable fixtures/copies; they do not constitute fresh Go/Docker/KMS runs.

## Scripts

- `check-pipeline-on-project.sh`: builds/uses `pipeline-tool`, generates pipelines for a target project, optionally runs smoke checks, and can deploy/check minikube services.
- `realtime-service-watch.sh`: prints Kubernetes service health snapshots and can fail CI on degraded services.
- `minikube-service-integration.sh`: runs in-cluster HTTP checks against services using a curl runner pod.
- `k3s-test-server-setup.sh`: provisions a fresh Ubuntu/Debian VPS for k3s testing — installs k3s/Go/helm/kompose/kubescape, builds `pipeline-tool`, deploys the lightweight example-voting-app, and runs `test-pipeline --run-kubernetes`. Needs root; KVM (not OpenVZ).
- `check-k3s-admin.py`: read-only root/systemd inspection before that legacy installer uses its admin config. Literal persistent/effective ExecStart, matching MainPID and actual root:root 0600 metadata are required. k3s redacts process argv; do not infer flags from /proc/cmdline. Unsupported profiles refuse with operator remediation; no restart/rotation/automatic repair.
- `test-k3s-admin.py`: synthetic root/mode/UID/systemd and shell-branch fixtures. Run only in its documented disposable Docker/tmpfs profile, never on a host: it writes the container's synthetic /etc/rancher/k3s/k3s.yaml.
- `ci-observer-config.py`: private client writer from a short-lived TokenRequest on stdin plus explicit public HTTPS/CA. Never copies admin config or grants authority; real scope is tested in conformance/ciscope. Its output belongs only to a separate trusted observer, never an untrusted build workspace.
- `k3s-demo-tests.sh`: full feature walkthrough of `pipeline-tool` on k3s against example-voting-app, split into sections 1-8 (unit tests, analyze, generate, static checks, cluster state, live checks, resilience+smoke, security scans). Run after `k3s-test-server-setup.sh`.

## Change Guidance

- Keep scripts POSIX-adjacent Bash with `set -euo pipefail`.
- Keep usage text current when adding flags or environment variables.
- Be careful with cleanup paths and Kubernetes resource names; many callers use these scripts from Jenkins.
- Quote variables that may contain paths, service names, or comma-separated option values.
