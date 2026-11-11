# Jenkins Kubernetes Context

These manifests define the isolated Jenkins controller and build roles.

## Files

- `namespace.yaml`: creates the `jenkins` namespace.
- `rbac.yaml`: controller SA with token opt-out and an empty former broad Role.
- `controller-storage.yaml` defines the private controller home.
- `deployment.yaml` / `controller-init.yaml`: pinned Jenkins 2.580.2 Debian/JDK21, zero controller executors, private operator bootstrap and signup disabled.
- `service.yaml`: ClusterIP; operator uses a loopback port-forward.
- `capabilities.yaml`: separate external launcher/deployer and credential-free job SAs.
- `admission.json` / `policy-parameters.yaml`: fail-closed legacy CI field policy; immutable images must be enrolled by the operator.
- `network-policy.yaml`: requires an enforcing CNI and live qualification; see the capability ADR and security handoff.

## Change Guidance

- Keep secret files as examples with placeholders; do not add real credentials.
- If readiness/liveness paths change, keep service checks and `SERVICE_PATHS` examples in sync.
- Resource requests and limits are tuned for minikube demos; increase deliberately for heavier local setups.
