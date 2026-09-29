# Kubernetes Context

This directory contains demo manifests for local Kubernetes/minikube workflows.

## Contents

- `deployment.yaml` defines a `batch/v1` Job that runs `pipeline-tool generate` against `/projects`.
- `jenkins/` contains namespace, RBAC, storage, deployment, service, and credential examples for Jenkins in minikube.
- `kuberadm` appears to be a project artifact; inspect it before assuming it is active deployment input.

## Change Guidance

- Keep manifests suitable for local demos unless the user explicitly asks for production hardening.
- Match service names, namespaces, and paths with `Jenkinsfile.minikube.example`, generated Jenkins deploy steps, and scripts.
- When changing Jenkins namespace or service names, update docs and scripts together.
