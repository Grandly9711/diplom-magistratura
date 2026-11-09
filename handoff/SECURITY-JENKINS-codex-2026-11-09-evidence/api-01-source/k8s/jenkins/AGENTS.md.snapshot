# Jenkins Kubernetes Context

These manifests run Jenkins inside the `jenkins` namespace on minikube.

## Files

- `namespace.yaml`: creates the `jenkins` namespace.
- `rbac.yaml`: service account and permissions Jenkins needs for Kubernetes integration.
- `pv-pvc.yaml`: local persistent storage for `/var/jenkins_home`.
- `deployment.yaml`: Jenkins controller deployment using `jenkins/jenkins:lts-jdk17`.
- `service.yaml`: exposes Jenkins HTTP and agent ports.
- `credentials-example.yaml`: example Kubernetes Secrets for Jenkins credentials.

## Change Guidance

- Keep secret files as examples with placeholders; do not add real credentials.
- If readiness/liveness paths change, keep service checks and `SERVICE_PATHS` examples in sync.
- Resource requests and limits are tuned for minikube demos; increase deliberately for heavier local setups.
