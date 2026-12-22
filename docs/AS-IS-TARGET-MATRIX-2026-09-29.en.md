# Matrix AS-IS / TARGET / FUTURE-OUT

<details>
<summary>In other languages</summary>

[Русский](AS-IS-TARGET-MATRIX-2026-09-29.md) · **English** · [简体中文](AS-IS-TARGET-MATRIX-2026-09-29.zh-CN.md)

</details>

<a id="матрица-as-is--target--future-out"></a>

Reconciling the old `docs/master-architecture-plan.md` with the accepted A′ requirements on 29.09.2026. AS-IS below is set by `internal/` and `scripts/` search; target documents describe requirements, not features implemented.

| # | Theme | Old plan (file: line, quote ≤ 15 words) | Current source (file: line) | Status: AS-IS/TARGET/FUTURE-OUT/Old | AS-IS in code (path or no) |
|---:|---|---|---|---|---|
| 1 | Reputable vault | `docs/master-architecture-plan.md:26`: Transactional SQLite journal on persistent storage; also `:41–43` | `handoff/AGENT-CONTEXT.md:77–80`; `handoff/ADR-2026-09-29-GITOPS-SCALE.md:14,18–19` | SQLite plan replaced by PostgreSQL operation store | No SQLite/PostgreSQL implementation in `internal/` or `scripts/` |
| 2 | TTL and Automatic Time Deletion | `docs/master-architecture-plan.md:9,28,318,334`: "TTL; manual destroy and durable automatic teardown" | `handoff/AGENT-CONTEXT.md:86–89` explicitly classifies Automatic Delete as FUTURE/OUT. `handoff/ADR-2026-09-29-GITOPS-SCALE.md:9` sets out a separate CR removal policy | FUTURE-OUT for TTL teardown in current thesis scope | No TTL/deadline/lifecycle implementation; there are limited removals of Pod in `internal/integration/kubernetes_resilience.go:583–614`, scanner Pod in `internal/generator/scanner.go:119–124` and demo resources in `scripts/` |
| 3 | Remove `SecureWorkload` CR and its workload | `docs/master-architecture-plan.md:28`: Removal, verification and recovery after partial cleanup are included in M3 | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:9`: default `retain`; `decommission` is a separate authorized Effect. `:36` Remains Specific Model of Design Right | TARGET | No CRD/controller or CR removal policy in `internal/` and `scripts/` |
| 4 | Transportation | `docs/master-architecture-plan.md:9,24`: «Tor/I2P delivery»; OCI by direct TLS, then one overlay | `handoff/AGENT-CONTEXT.md:82–89`: `direct_mtls` and selected Tor profile `i2p_destination_tls` - Extensibility demonstration, not production transport | TARGET; production I2P — FUTURE-OUT | No transport adapter or transport profile identifiers in `internal/` and `scripts/` |
| 5 | Onion/I2P service publication | `docs/master-architecture-plan.md:29,260,333`: "Separate ServicePublisher for Onion/I2P" | `handoff/AGENT-CONTEXT.md:86–89` restricts I2P transport; `handoff/ADR-2026-09-29-GITOPS-SCALE.md:14` refers to publication status as an adapter, but does not fix the contract Onion/I2P publisher. | FUTURE-OUT for the stated old plan I2P production; scope Tor publisher not installed | No publisher, gateway or publish/unpublish implementation in `internal/` and `scripts/` |
| 6 | ML / Recovery Advisor | `docs/master-architecture-plan.md:11,32,310`: "optional ML advisor" | `handoff/AGENT-CONTEXT.md:82,214–225`: trained Advisor is required as thesis result; runtime uses RulesPolicy fallback, Advisor has no authority | TARGET; Optional Advisor as the goal of the diploma result is outdated | No Recovery Advisor, `RulesPolicy` or ML runtime in `internal/` and `scripts/` |
| 7 | Argo CD and `SecureWorkload` CRD | `docs/master-architecture-plan.md:33`: "CRD if required Kubernetes -native API/lifecycle" | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:3,7–8,14,28–30`; `handoff/AGENT-CONTEXT.md:12–15` | TARGET product, accepted; not implemented | No Argo adapter, `SecureWorkload` CRD or controller in `internal/` and `scripts/` |
| 8 | Scaling and HA | `docs/master-architecture-plan.md:26–27`: First operational configuration without HA Separate Stage with General Store, CAS/fencing | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:17–21,30`; `handoff/AGENT-CONTEXT.md:12–15` | TARGET product: several Controller /worker, PostgreSQL lease/epoch/CAS; single-worker is acceptable as a test profile, not as a model limitation | No Controller /worker replicas or lease/epoch coordination in `internal/` and `scripts/` |
| 9 | Helm, Skaffold, Kompose | In the old plan, there is no separate contract for these instruments. | `handoff/AGENT-CONTEXT.md:86–89` lists Helm, Skaffold and Kompose as FUTURE/OUT A′ | FUTURE-OUT for A′; current calls - legacy generator | Legacy commands are generated in `internal/generator/generator.go:534,536,782–801`; scope checking in wrapper does not turn commands into trusted A′ |
| 10 | Signed performance appraisal | In the old plan, a separate attestation contract was not found. | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md:3,5–11`; clarification in `handoff/ADR.md:3,7–11` | TARGET; format accepted, runtime not implemented | No `VerifiedOutcomeAttestation`, DSSE release or verification in `internal/` and `scripts/` |
| 11 | Name of the independent observer | In the old plan, `ObservationWitness` was not found. | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md:17`; `handoff/AGENT-CONTEXT.md:16,227–232` | TARGET vocabulary: new API/docs uses `ObservationWitness`; old SQL/`Witness` charts are compatible links | No Witness /ObservationWitness process or API in `internal/` and `scripts/` |
| 12 | Exact purpose: cluster / namespace / Deployment / container | `docs/master-architecture-plan.md:19`: "One stateless Deployment in a dedicated namespace" | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:7`; `handoff/README.md:146–153` (I01–I08) | TARGET; Exact Purpose and Ownership – A′ Requirements | Live checks require context/namespace/workload/container and check the container: `internal/integration/integration.go:116–133,271–280`. Jenkins deploy wrapper directly marks the constraint: `internal/generator/generator.go:647–666,669–706`; generated `apply` retains a wide legacy scope |
| 13 | Identity of the Kubernetes cluster | Cluster identity contract not found in the old plan | `handoff/README.md:151–152` (I06–I07); `handoff/AGENT-CONTEXT.md:77–78` | TARGET: Identity stronger than context/cluster in kubeconfig | `internal/integration/kubernetes.go:408–424,435–457` anchors kubeconfig snapshot and compares the cluster name; there is no cryptographic verification of endpoint/CA/incarnation in this way. |
| 14 | Context and `update-context` | In the old plan `update-context` / context isolation rules are not found | `handoff/IMPLEMENTATION-STATUS-2026-09-29.md:7–10`; `handoff/README.md:151–153` (I06–I08) | AS-IS for lack of executable `update-context` and snapshot/scoping; this is not cluster identity proof or namespace/workload authorization | Snapshot/context pinning: `internal/integration/kubernetes.go:408–434`; deploy snapshot: `internal/generator/generator.go:669–704`; search for `update-context` in production code gave no matches, only test bans |

<a id="проверка-as-is"></a>

## Verification of AS-IS

The commands are made from the root of the tree. The result applies only to the current `internal/` and `scripts/`; a string match/absence does not confirm behavior outside the found code.

| Command | Summary result |
|---|---|
| `rg -n 'SQLite\|PostgreSQL\|database/sql\|sqlite\|postgres' internal scripts` | No match: no connected operation store found in current Go/shell- code |
| `rg -n 'TTL\|destroy_after\|acceptedAt\|expiresAt' internal scripts` | No match. |
| `rg -n 'Tor\|I2P\|i2p_\|tor_\|onion\|Argo CD\|SecureWorkload\|Recovery Advisor\|ObservationWitness\|VerifiedOutcomeAttestation\|DSSE' internal scripts` | No match. |
| `rg -n 'scale down\|replica patch\|rollout restart\|delete --raw' internal/integration scripts` | Opt-in resilience fault tests and limited Pod cleanup found; not TTL/controller teardown |
| `rg -n 'skaffold run\|helm upgrade\|kompose convert\|kubectl apply' internal/generator/generator.go` | Skaffold, Helm, Kompose generators and wide manifest/kustomize apply commands found |
| `rg -n 'update-context' internal scripts` | Only test checks of line prohibition were found; no executable calls were found |
| `rg -n 'pinKubernetesContext\|verifyKubernetesClusterBinding\|--kubeconfig\|--context' internal/integration internal/generator scripts` | snapshot/context binding and scoped deploy helpers found; comparison of `--kube-cluster` by name from kubeconfig |

<a id="неясно"></a>

## Unclear.

- ADR 29.09 does not determine whether the Tor Onion service publication is included in the target product separately from Tor transport; later documents clarify I2P demo/out-of-scope, but do not give a full contract to the Tor publisher.
- The ADR GITOPS-SCALE accepts the `retain` by default and a separate authorized `decommission`, but the right model for `decommission`, CRD/status schema and the field owner table are left to a separate design (`handoff/ADR-2026-09-29-GITOPS-SCALE.md:9,36`).
- Multi-cluster remains FUTURE/OUT as runtime thesis scope (`handoff/AGENT-CONTEXT.md:87–89`). ADR GITOPS-SCALE allows such an architecture, but it is forbidden to declare it working without a separate two-cluster e2e (`handoff/ADR-2026-09-29-GITOPS-SCALE.md:20,36`).
- There are no contradictions between the two ADR s from 29.09: the later ADR refines the Argo/CRD/HA status and attestation format without weakening security requirements.
