# Fable report

<details>
<summary>In other languages</summary>

[Русский](FABLE_STATUS.md) · **English** · [简体中文](FABLE_STATUS.zh-CN.md)

</details>

<a id="отчёт-fable"></a>

Updated: 2026-09-09. Area: M0.5, the existing opt-in Kubernetes resilience test utility. Ownership limits: [README Coordination](README.en.md).

<a id="статус"></a>

## Status

| The challenge | Status |
|---|---|
| F1. Correct restoration of replicas | Implemented by Fable, reinforced and accepted by Astra |
| F2. Confirmation of the outcome of scenarios | Implemented by Fable, reinforced and accepted by Astra |

M0.5 is adopted in the software part after additional verification and correction of boundary cases. The live cluster did not start, fault injection was not performed, so operational acceptance on real minikube/k3s remains a separate allowed run. The `internal/integration/**` area has been vacated for joint M0.2 inspection and preparation.

<a id="изменённые-файлы"></a>

## Modified files

- `internal/integration/kubernetes_resilience.go`: Target identity, replicas preservation, cleanup with context, proof machine, three scenarios with preconditions.
- `internal/integration/kubernetes_resilience_observe.go` is a new file: target-scoped surveillance workload, its pod and related services.
- `internal/integration/kubernetes_resilience_test.go`: Focused regression of scenarios and protective conditions.
- `internal/integration/kubernetes_fake_cluster_test.go` is a new file: a fake cluster that emits kubectl JSON and applies mutations to the cooperative cluster.
- `internal/integration/integration.go` is a `collectKubernetesResilience` call without the snapshot collector setting.
- `internal/integration/kubernetes_test.go` – fixture `healthyDeploymentsJSON` adds `namespace` and `uid`.
- `internal/domain/kubernetes.go` is a compatible addition to `ResilienceTest`: `Evidence` and `EvidenceLimits`, both `omitempty`.

Outside the selected area, nothing has changed.

<a id="f1-восстановление-replicas"></a>

## F1. Restoration of replicas

| Situation | It was. | Stallo |
|---|---|---|
| `spec.replicas: 0` | Recovery to 1 replica, initial state silently changed | The script gets `not_run`, no mutation. |
| `spec.replicas` is missing | 1 was used as the "original" value. | The scenario is not started: the value was not observed |
| `spec.replicas: 3` | Preserved through `replicas < 1 → 1` clamping | Preserves the exact observed value, clumping removed |
| Selector has coincided with several deployments. | `items[0]` was mutated, and it mutated. | Refusal to list candidates, `not_run`, no mutation |
| Cancellation of context after scale-down | `restore` was on the canceled context and always fell. | Cleanup receives an independent 30 s limit; the attempt and its outcome are reported |
| `kubectl scale --replicas=0` returned the error | Return failed without cleanup | The result is marked unknown, the cleanup is performed. |
| Object swapped between scale-down and restore | Restoration applied to an object with the same name | UID is tested atomically in the same JSON Patch, the object is not changed. |
| Restore error | Part of the context was lost. | The message contains an initial error, a restore error, and a warning about a possible zero state. |
| No UID on target | The mutation was carried out. | Script won't run |

<a id="f2-подтверждение-результата"></a>

## F2. Confirmation of result

| Situation | It was. | Stallo |
|---|---|---|
| Snapshot immediately after the action | Old healthy pods gave success in milliseconds | Observation is accepted only after the action and only together with the proof of the action itself. |
| Rollout restart | Any healthy snapshot | Requires a new post-action `restartedAt`, then confirmed generation and readiness |
| Generation is not available | Not considered. | Fallback requires new non-empty Pod UID and post-action `creationTimestamp`; limitation recorded in `EvidenceLimits` |
| Delete pod | Any healthy snapshot | UID-conditioned delete; original Pod has disappeared, new ready Pod of the same owned ReplicaSet has appeared |
| Survivor of neighbouring Pod | Could be considered confirmation. | Replacement must be absent from the UID set taken before removal |
| Scale restore | Any healthy snapshot | `spec.replicas` returned to the recorded value on the same UID, and the same target is ready again. |
| Aliens or same-label pods/services | Namespace-wide/label-only snapshot distorted recovery | Pod is allowed on UID chain Deployment → ReplicaSet → Pod; services – on pod template labels |
| Timeout, Cancellation, Unknown Results | It could have looked like a normal failure. | Separate wording: `recovery was not confirmed`, `unknown result` |
| Scenario not executed | Was absent from the report or looked harmless. | Machine status `not_run`; general integration report becomes unsuccessful |
| Second Failure After the First Failure | The injection was carried out without a doubt. | Before each fault preconditions are reread: same goal, positive desired, workload healthy |
| `RecoverySeconds` | Filled up when you failed. | Completed only upon confirmation |

<a id="ключевые-решения"></a>

## Key decisions

1. **Rejection instead of guessing.** Preflight does not trigger a mutation unless there is UID, an exact initial replicas number, a single target, a live owner chain, or a healthy workload.
2. **Cleanup doesn't inherit cancellation.** `restoreDeploymentReplicas` uses `context.WithTimeout(context.WithoutCancel(ctx), 30s)`. This gives a limited attempt at recovery; its error remains in the report and is not declared a success.
3. **Verification and effect are combined.** Scale-down/restore uses JSON Patch: `test /metadata/uid` operation precedes `replace /spec/replicas` in a single API request.
4. **The evidence is about action.** Rollout requires a new `restartedAt`; fallback and pod replacement require a new UID and post-action creation time.
5. **Health is the workload itself.** Pod is resolved via ownerReferences Deployment → ReplicaSet → Pod, including `matchExpressions`; services are selected by pod template labels.
6. **Restrictions are being recorded.** Unavailable generation, pod, services or timestamps are included in `EvidenceLimits`. `unknown`/`not_run` is not a success.

<a id="проверка"></a>

## Verification

The final joint audit of 2026-09-09:

```text
go test -buildvcs=false -count=1 ./...                                  PASS
go test -buildvcs=false -race -count=1 ./internal/generator ./internal/integration  PASS
go vet -buildvcs=false ./...                                            PASS
go build -buildvcs=false -o /tmp/pipeline-tool-m05 .                    PASS
gofmt -l internal/cli internal/domain internal/generator internal/integration internal/projectfs  пусто
```

`-buildvcs=false` is used because of an empty or inoperable `.git` metadata.

<a id="покрытие-тестами"></a>

### Coverage of tests

All tests use fake command runner and fake cluster, live Kubernetes does not run.

Purpose and replicas: clear zero against missing field, ambiguous selector at parsing level and report level, goal without UID, restoration of the exact value of 3 replicas.

Rollout restart: fresh action annotation, stale/concurrent generation, incomplete rollout, fallback without generation, empty UID, missing creation timestamp, same-label alien Pod, substituted target and cancellation of surveillance.

Pod deletion: Confirmed owned replacement, original Pod not gone, other ReplicaSet, missing ownerReferences and reusing the name with another UID.

Health: Others’ unhealthy resources don’t fail recovery, healthy same-label Pod doesn’t mask the failure of a chosen target, `matchExpressions` is supported through the owner chain, and connected service without endpoints fails verification.

Sequence: Three scenarios in a row with each confirmed; cancellation or degradation after the first scenario prevents the next failure from being performed.

Scale: miss zero and unknown replicas, miss target without UID, cleanup after cancellation, atomic UID-test, unknown scale-down result, restore error with original error, substituted object, bound cleanup context and unrecovered workload without false success.

<a id="ограничения"></a>

## Limitations

- Crash recovery is not guaranteed. If the process is killed between scale-down and restore, the workload remains at zero. Durable lifecycle is M3, but it is not implemented here.
- Cleanup is limited to 30 c. With a slower API, server restore may not be able to keep up; this is reported, but the state is not corrected.
- Identity verification relies on `metadata.uid` from the `kubectl` output. If RBAC hides the field, the script does not run at all. This is a conscious choice in favor of security.
- Pod ownership requires a readable ownerReferences and a separate list of ReplicaSet. Insufficient RBAC gives an unsuccessful preflight.
- Only Deployment is supported. StatefulSet, DaemonSet and Rollout are not recognized.
- Metrics are a mandatory preflight measurement. If they are disabled or not actually assembled, fault scenarios are not executed.
- All checks are run on a fake cluster. The behavior of real `kubectl` on the confirmed cluster was not tested.
- Fault injector remains opt-in test utility. Autonomous Recovery Controller, SQLite Journal and ML were not created.

<a id="следующая-интеграция"></a>

## Next integration

1. **Indicate evidence in CLI.** `Evidence` and `EvidenceLimits` are available in JSON; the human-readable CLI is still printing an abbreviated result.
2. **M0.2 target scope.** Explicit cluster/context/workload/container should replace the practical selector-based input, retaining the UID owner chain.
3. **Live acceptance.** Needs a separate isolated minikube/k3s run with a metrics-server selected by Deployment and a cleanup check.

<a id="удалённый-код"></a>

## Deleted code.

- `firstDeploymentName` - no calls; returned the first item of the list and contradicted the rejection of the ambiguous goal.
- `firstPodName`, `selectResiliencePod`, and `selectResilienceDeployment` are replaced by target selection through workload observation.
- `waitForKubernetesRecovery`, `kubernetesSnapshotHealthy` and `TestKubernetesSnapshotHealthyRejectsDegradedSnapshot` were the namespace-wide tests that had to be removed from M0.5. The snapshot build itself (`collectKubernetesSnapshot`, `buildKubernetesSnapshot`) is untouched and is still used by the `--watch` mode with its tests.
