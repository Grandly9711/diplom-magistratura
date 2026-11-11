# Jenkins Kubernetes Context

These manifests run Jenkins inside the `jenkins` namespace on minikube.

## Files

- `namespace.yaml`: creates the `jenkins` namespace.
- `rbac.yaml`: controller SA with token opt-out and an empty former broad Role.
- `controller-storage.yaml`: new private controller home; `pv-pvc.yaml` is retained legacy storage, not automatically migrated.
- `deployment.yaml` / `controller-init.yaml`: pinned Jenkins 2.580.2 Debian/JDK21, zero controller executors, private operator bootstrap and signup disabled.
- `service.yaml`: ClusterIP; operator uses a loopback port-forward.
- `capabilities.yaml`: separate external launcher/deployer and credential-free job SAs.
- `admission.json` / `policy-parameters.yaml`: fail-closed legacy CI field policy; immutable images must be enrolled by the operator.
- `network-policy.yaml`: requires an enforcing CNI and live qualification; see the capability ADR and security handoff.
- `credentials-example.yaml`: legacy placeholder example, excluded from the isolated reference setup.

## Change Guidance

- Keep secret files as examples with placeholders; do not add real credentials.
- If readiness/liveness paths change, keep service checks and `SERVICE_PATHS` examples in sync.
- Resource requests and limits are tuned for minikube demos; increase deliberately for heavier local setups.
