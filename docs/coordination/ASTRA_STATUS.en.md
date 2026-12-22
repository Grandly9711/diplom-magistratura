# Astra - progress

<details>
<summary>In other languages</summary>

[Русский](ASTRA_STATUS.md) · **English** · [简体中文](ASTRA_STATUS.zh-CN.md)

</details>

<a id="astra--ход-работы"></a>

Updated: 2026-09-09. M0.1 and M0.3a are complete software. Fable's M0.5 implementation has been further adopted and patched; software regressions are ongoing. M0 is not complete.

<a id="m01--аргументы-команд"></a>

## M0.1 - Team Arguments

- Image reference is validated before files are written; existing tag/digest is saved, and `:latest` is added only when files are not.
- The dynamic values are the separate POSIX shell and Groovy encoders. Scanner/framework/Helm arguments maintain boundaries and do not change the structure of the team.
- Impermissible image references, NUL, invalid UTF-8 and option-like positional values are rejected prior to Jenkinsfile’s publication.
- Helm chart discovery reads the literal path through `ReadDir`, so spaces and glob meta-symbols in the project name do not affect search.

Key paths: `internal/generator/{command,image,generator,security}.go`, their focused tests, `internal/projectfs/projectfs.go` and `internal/cli/command_safety_test.go`.

<a id="m03a--честные-исходы-buildtestbenchmarkscanner"></a>

## M0.3a - Fair build/test/benchmark/scanner outcomes

- The Python test stage distinguishes between a successful pytest, no tests with exit code 5, and a real failure; the error no longer turns into a success.
- C build and benchmark retain the original exit code. Benchmark first cleans the old artifact, records the result to Jenkins error and publishes a text report.
- Scanner lifecycle cleans old artifacts, creates server-generated Pod, checks UID, waits for the termination of a particular container, saves logs/status/report and removes only the same UID through raw DeleteOptions.
- Timeout, launcher/process failure, policy findings, incomplete report and unknown coverage are reported separately. The failure of one scanner does not hide and does not prevent the collection of evidence of the second.
- Kube-bench uses dedicated exit code 42 for findings. A successful scanner with unknown coverage makes build `UNSTABLE`, findings kube-bench - `FAILURE`.

M0.3b remains: the current Kubescape exit does not reliably distinguish policy denial from runtime/process failure without a fixed and verified version of CLI. This is clearly `failed_or_denied` in the report, so M0.3 isn't completely closed yet.

Key paths: `internal/generator/{outcome,scanner}.go`, `generator.go`, `security.go` and focused tests; the tools detector in `internal/integration/integration.go` takes into account GNU `timeout`.

<a id="приёмка-m05--resilience-correctness"></a>

## M0.5 - Resilience Correctness

The original handoff Fable added exact replicas saving, separate cleanup context and post-action evidence. In an independent review, cases were found and corrected in which a missed scenario could leave the overall report successful, an alien Pod with the same labels could get into evidence, and a UID test was performed separately from the mutation.

- `unknown` and `not_run` are machine statuses of `ResilienceTest`; when aggregated, both make integration report unsuccessful.
- `--failure-tests` includes Kubernetes checks. Without successfully assembled `--metrics`, fault scenarios are not launched and the report is clearly unsuccessful.
- Pod s are selected via the UID `Deployment → ReplicaSet → Pod` chain, not just by labels; this supports deployment selectors with `matchExpressions` and excludes other people's same-label Pod.
- Rollout restart requires a modified post-action annotation `kubectl.kubernetes.io/restartedAt`. When unavailable, the fallback generation accepts only ready Pod with the new non-empty UID and post-action `creationTimestamp`.
- Pod deletion sends raw `DeleteOptions` from UID-precondition; recreated Pod with the same name is not deleted.
- Scale-down and restore use a single JSON Patch with UID `test` operation before `replicas replace`. Cleanup works after the caller context is canceled and is limited to 30 seconds.
- Before each fault, UID, the positive desired state and the health of the chosen workload are re-checked.

Main paths: `internal/integration/{integration,kubernetes_resilience,kubernetes_resilience_observe}.go`, fake-cluster and focused tests, compatible `Evidence`/`EvidenceLimits` fields in `internal/domain/kubernetes.go` `internal/cli/run.go` documents mandatory flags and rejects scale scenarios without a general failure-test opt-in.

<a id="проверка"></a>

## Verification

| Command/check/check/check/check/check-up | Result |
|---|---|
| `go test -buildvcs=false -count=1 ./...` | PASS |
| `go test -buildvcs=false -race -count=1 ./internal/generator ./internal/integration` | PASS |
| `go vet -buildvcs=false ./...` | PASS |
| `go build -buildvcs=false -o /tmp/pipeline-tool-m05 .` | PASS |
| `gofmt -l internal/cli internal/domain internal/generator internal/integration internal/projectfs` | empty |
| The Real Groovy/Jenkins Runtime | It didn't start; `groovy` is missing |
| Live minikube/k3s and fault injection | never-started |

`-buildvcs=false` is required due to the empty or inoperable `.git` metadata in the working directory; the Git code is not initialized or restored.

<a id="следующий-шаг-и-ограничения"></a>

## Next step and limitations

The next sequential sub-step is M0.2: explicit cluster/context/namespace/workload/container and removal of namespace -wide image rewrite. This is followed by M0.4 lifecycle events, M0.6 secure file publishing and M0.7 demo hardening.

Supported image reference profile in M0.1 is intentionally already a full Docker grammar. The syntactically correct digest does not yet test the credibility of the content – it is M2. M0.3a does not prove that scanners are performed in real Jenkins. M0.5 is programmatically validated by a fake cluster, but operational acceptance requires a separate isolated live run with the target selected and the cleanup observed.

<a id="источники-синтаксиса"></a>

## Sources of syntax

Groovy coding is coordinated with [single-line](https://docs.groovy-lang.org/latest/html/documentation/core-syntax.html#_single_quoted_string), pytest no-tests with [Official exit codes](https://docs.pytest.org/en/stable/reference/exit-codes.html), kube-bench findings with [flag `--exit-code`](https://github.com/aquasecurity/kube-bench/blob/main/docs/flags-and-commands.md). UID raw-delete is tested on [implementation of kubectl](https://github.com/kubernetes/kubectl/blob/master/pkg/cmd/delete/delete.go), and the resource chain relies on [Kubernetes ownerReferences](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/).
