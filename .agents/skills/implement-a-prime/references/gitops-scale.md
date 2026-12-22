# GitOps and scale contracts for NeGNU SHUE

## Primary profile — independent verification

Follow [the operator guide](../../../../cmd/negnu/OPERATIONS.md). Argo CD manages the Deployment and the DeploymentVerification request. The observer reads the registered target, checks approval, rollout, controller ownership, runtime image and readiness, then writes only the named request status. An unauthenticated, expired, partial or stale observation cannot produce a verified result. The CLI verifies the signed report against independently supplied trust and the current request identity. Argo CD health is a projection. Keep release and witness keys separate.

Test the observer with a scoped identity, real API and local Argo CD health evaluator. Distinguish fixture status from a live rollout. A real Git sync, Deployment controller and kubelet are needed for a complete cluster experiment. Consult the local `ROADMAP.md` at the repository root when available.

## Standalone profile — SecureWorkload

The [September ADR](../../../../handoff/ADR-2026-09-29-GITOPS-SCALE.md) and the following ownership and scaling requirements apply to standalone execution. Keep its targets separate from the primary profile.

## Ownership and adapter

- Argo CD applies only a versioned `SecureWorkload` CR. A′ is sole writer of protected Deployment fields through Guard and Executor. Do not give Argo a tracking label or child `ownerReference` that enables its prune/garbage collection to delete the protected Deployment.
- The watch adapter calls asynchronous `SubmitIntent`; use the same application boundary for CLI/Jenkins. Deduplicate by verified cluster identity + namespace + CR UID + generation + spec digest + `client_request_id`. A repeated watch or status write must not dispatch again.
- Status subresource reports `observedGeneration`, operation/attempt IDs, conditions and attestation reference. Health for the **current** generation: UNKNOWN → Progressing; ATTENTION_REQUIRED → Degraded; succeeded with signed attestation → Healthy. `Synced` only means CR was applied. Status and health are not CI proof.
- Default deletion policy retains Deployment. Authorized decommission is a separate guarded effect; finalizer persists through uncertain outcomes and has an operator resolution procedure. Neither CR deletion nor prune grants mutation authority.

## Architecture and scaling

- Domain/application own intent, plan, state, Guard and ports; `controller-runtime`, Kubernetes, PostgreSQL, KMS, ObservationWitness and status publication are adapters wired at a composition root. No Argo/client-go type in pure domain decisions.
- New SQL base includes ControlDomain, Placement and CoordinationScope keys, versions, immutable identities, and lease/epoch/CAS. Never rely on a process singleton. Before I/O, worker checks current scope epoch; after possible dispatch, failover observes/reconciles instead of blind retry. Database leases do not fence a Kubernetes API request already in flight.
- First demonstrate one cluster/workload path in `envtest` and `kind` plus real Argo. Production claim requires two Controller/worker replicas, two independent scopes, repeated watch, stale epoch, crash after dispatch marker, multiple workloads, rotation/revoke, upgrade/restore, backpressure and defined load/SLO. Multi-cluster needs separate e2e.
- Commit signature or Argo tracking fields do not alone prove release authorization. Bind release authority to principal, revision, spec digest, exact target, `client_request_id` and transport.
