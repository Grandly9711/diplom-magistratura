# Kubernetes Integration Testing and Observability Implementation Context

<details>
<summary>In other languages</summary>

[Русский](kubernetes-observability-integration-plan.ru.md) · **English** · [简体中文](kubernetes-observability-integration-plan.zh-CN.md)

</details>

<a id="kubernetes-integration-testing-and-observability-implementation-context"></a>

<a id="goal"></a>

## Goal

`pipeline-tool` must evolve from a Jenkinsfile generator into a CI/CD validation tool that can:

- generate Jenkins pipelines for Kubernetes deployments on `minikube`, `k3s`, or an existing external cluster;
- run live Kubernetes integration checks for nodes, pods, deployments, services, endpoints, and events;
- provide real-time state tracking during validation;
- export machine-readable reports for dashboards;
- generate or support Prometheus, Grafana, Jenkins, benchmark, failure, and DORA metric views.

The implementation should stay incremental. Default unit tests must not require a live Kubernetes cluster.

<a id="current-state"></a>

## Current State

The current Go integration flow in `internal/integration` can:

- generate a Jenkinsfile in an isolated output directory;
- validate expected Jenkins stages and commands;
- optionally check that local tools exist;
- optionally check `minikube status`, start minikube, and call `kubectl cluster-info`;
- support `k3s`/`external` runtimes through the current `kubectl` context without trying to start cluster services;
- collect Kubernetes node, pod, deployment, service, endpoint, event, log, watch, and metrics report data;
- generate Prometheus, Grafana, and Jenkins observability starter assets;
- generate a Jenkins `pipeline-report.json` and archive report/dashboard artifacts.

The repository also has Bash helpers:

- `scripts/minikube-service-integration.sh` runs in-cluster HTTP smoke checks through a temporary curl pod.
- `scripts/realtime-service-watch.sh` prints service/pod readiness snapshots and optional NodePort HTTP checks.

These scripts are useful references, but the main CLI should expose first-class Go commands/options.

<a id="cli-shape"></a>

## CLI Shape

Extend `test-pipeline` first:

```bash
pipeline-tool test-pipeline ./project \
  --deploy \
  --run-kubernetes-checks \
  --kubernetes-runtime k3s \
  --namespace default \
  --selector app=myapp \
  --watch \
  --watch-interval 5s \
  --watch-duration 2m \
  --metrics \
  --events \
  --logs \
  --output-report integration-report.json
```

Potential later commands:

```bash
pipeline-tool observe-k8s --namespace default --watch --metrics
pipeline-tool generate-observability ./project --prometheus --grafana --jenkins --dora
pipeline-tool report-dora --input ./pipeline-reports
```

<a id="domain-model-additions"></a>

## Domain Model Additions

Add structured options to `domain.IntegrationOptions`:

```go
Kubernetes struct {
    Runtime       string
    Namespace     string
    Selector      string
    Watch         bool
    WatchInterval string
    WatchDuration string
    Metrics       bool
    Events        bool
    Logs          bool
}

Observability struct {
    Enabled      bool
    Dashboards   bool
    Prometheus   bool
    Grafana      bool
    Jenkins      bool
    Benchmarks   bool
    DORA         bool
    FailureTests bool
}
```

Keep durations as strings in `domain` if CLI parsing should remain simple, or use `time.Duration` if validation belongs in CLI.

Add report fields:

```go
Kubernetes *KubernetesReport `json:"kubernetes,omitempty"`
Metrics    *MetricsReport    `json:"metrics,omitempty"`
```

<a id="kubernetes-checks"></a>

## Kubernetes Checks

For `--run-kubernetes-checks`, run checks through `kubectl`.

Runtime behavior:

- `minikube`: verify/start the configured minikube profile, then update the kubectl context;
- `k3s`: require an existing kubectl context, usually from `KUBECONFIG=/etc/rancher/k3s/k3s.yaml`;
- `external`: require an existing kubectl context and do not attempt cluster bootstrap.

For IoT and single-board deployments, prefer `--kubernetes-runtime k3s` with an image registry reachable by the cluster.

Use JSON output and parse it with the standard library:

```bash
kubectl get nodes -o json
kubectl get pods -n <namespace> -o json
kubectl get deploy -n <namespace> -o json
kubectl get svc -n <namespace> -o json
kubectl get endpoints -n <namespace> -o json
kubectl get events -n <namespace> --sort-by=.lastTimestamp -o json
```

Core pass/fail rules:

- all nodes must be Ready;
- selected pods must be Running or Succeeded;
- selected pods must have Ready condition true unless Succeeded;
- container waiting reasons such as `CrashLoopBackOff`, `ImagePullBackOff`, `ErrImagePull`, and `CreateContainerConfigError` should fail;
- container restart counts should be recorded and can fail above a configurable threshold later;
- deployments must have desired replicas available;
- services should have endpoints unless explicitly exempted;
- recent warning events should be surfaced in the report.

<a id="real-time-watch"></a>

## Real-Time Watch

When `--watch` is set, poll Kubernetes state until `--watch-duration` expires.

Each snapshot should include:

- timestamp;
- ready nodes / total nodes;
- ready pods / total pods;
- total container restarts;
- available deployments / total deployments;
- services with endpoints / total services;
- optional CPU/memory metrics;
- degraded object names and reasons.

Example console output:

```text
[12:30:05] nodes 1/1 | pods 4/4 | deployments 2/2 | endpoints 2/2 | restarts 0
[12:30:10] nodes 1/1 | pods 3/4 | deployments 1/2 | endpoints 1/2 | restarts 1 | degraded api-7f9c
```

Exit code:

- `0` if final state is healthy and no fatal degradation was observed;
- `1` if nodes, pods, deployments, or endpoints are degraded.

<a id="metrics"></a>

## Metrics

When `--metrics` is set, try:

```bash
kubectl top nodes
kubectl top pods -n <namespace>
```

If metrics-server is unavailable, record a warning check instead of failing the whole integration test by default.

Metrics to capture:

- node CPU and memory;
- pod CPU and memory;
- pod restarts;
- deployment availability;
- rollout duration;
- service endpoint availability.

<a id="dashboard-assets"></a>

## Dashboard Assets

Add an `observability/` generator later:

```text
observability/
  prometheus/
    prometheus.yml
    alert-rules.yml
  grafana/
    dashboards/
      kubernetes-overview.json
      jenkins-pipeline.json
      dora-metrics.json
      benchmark-results.json
  jenkins/
    pipeline-metrics.md
```

Prometheus/Grafana should visualize data emitted by:

- Kubernetes metrics-server / kube-state-metrics;
- Jenkins Prometheus plugin if available;
- generated pipeline reports;
- benchmark reports;
- DORA reports.

<a id="jenkins-metrics"></a>

## Jenkins Metrics

Generated Jenkins pipelines should eventually archive:

```text
pipeline-report.json
integration-report.json
benchmark-results.json
```

Useful Jenkins/pipeline metrics:

- build duration;
- test duration;
- deploy duration;
- queue time if available;
- success/failure status;
- branch and commit;
- deployment target;
- generated image name;
- rollback/failure information.

<a id="benchmarks"></a>

## Benchmarks

Add opt-in benchmark support:

```bash
--benchmarks
```

Possible defaults:

- Go: `go test -bench=. ./...`
- Node: `npm run benchmark` if script exists
- Python: `pytest --benchmark-only` if configured
- HTTP: later support `k6`, `hey`, or `wrk` only when explicitly configured

Benchmark results should be stored as artifacts and optionally shown in Grafana.

<a id="failure-and-resilience-tests"></a>

## Failure and Resilience Tests

Failure tests must be opt-in:

```bash
--failure-tests
```

Possible checks:

- delete one selected pod and measure recovery time;
- rollout restart a deployment and measure availability recovery;
- scale deployment down/up and measure endpoint recovery.

Never run destructive tests by default.

Current implemented scope:

- `--failure-tests` is the explicit mutation opt-in and enables Kubernetes checks; successfully collected `--metrics` are required before injecting a fault;
- require `--selector`; without it, record machine status `not_run`, make the report unsuccessful and perform no mutation;
- rollout restart the selected deployment and require action-linked generation or fresh owned-Pod evidence;
- delete one owned Pod through raw DeleteOptions with a UID precondition and confirm its owned replacement;
- with `--scale-failure-test`, atomically test Deployment UID while scaling to zero and restoring the exact original replica count;
- run real HTTP smoke checks with `--smoke-url` before and after failure tests;
- write resilience results to the JSON report under `kubernetes.resilience`.

Additional resilience work that can be implemented later:

- improve scale down/up checks with service-specific endpoint verification;
- auto-detect service URL or manage `kubectl port-forward` for smoke checks;
- support configurable recovery timeout separate from watch duration;
- collect warning events and degraded pod logs immediately after a failed resilience test;
- add benchmark comparison before/after failure actions;
- add optional chaos scenarios through a dedicated tool such as Chaos Mesh or LitmusChaos.

<a id="dora-metrics"></a>

## DORA Metrics

Persist pipeline events:

```json
{
  "commit": "abc123",
  "branch": "main",
  "build_started_at": "2026-05-31T10:00:00Z",
  "deployed_at": "2026-05-31T10:05:00Z",
  "deployment_status": "success",
  "rollback": false,
  "recovery_time_seconds": 0
}
```

Use these events to calculate:

- deployment frequency;
- lead time for changes;
- change failure rate;
- MTTR.

Current implemented scope:

- `--dora` adds a Jenkins stage that writes `dora-report.json`;
- `dora-report.json` is archived as a Jenkins artifact;
- the report includes commit, branch, build URL, build number, build/deploy timestamps, deployment status, deployment strategy, rollback flag, and recovery time placeholder;
- generated observability notes include `observability/jenkins/dora-metrics.md`;
- integration JSON report records that DORA context is enabled;
- `report-dora --input <dir>` recursively aggregates archived `dora-report.json` files;
- aggregated JSON can be written with `--output-report`;
- aggregated metrics include deployment frequency, average lead time, change failure rate, MTTR, rollback count, and event totals;
- aggregated DORA metrics can be exported in Prometheus text format with `--prometheus-output`;
- `serve-dora --input <dir> --listen :9091` exposes aggregated DORA metrics through `GET /metrics`;
- generated Grafana dashboards include panels for DORA deployment frequency, lead time, change failure rate, and MTTR.

Additional DORA work that can be implemented later:

- calculate deployment frequency from successful deployment events;
- calculate lead time from commit timestamp to deploy timestamp instead of build timestamp;
- calculate change failure rate from failed deployment or rollback events;
- calculate MTTR from failure and recovery events;
- package and run the DORA HTTP exporter as a Kubernetes Deployment/Service;
- add Grafana provisioning for the DORA exporter datasource when used outside the main Prometheus datasource.

<a id="advanced-observability-and-resilience-extensions"></a>

## Advanced Observability and Resilience Extensions

Next implementation layer:

- package `serve-dora --input <dir> --listen :9091` as a Kubernetes workload;
- optionally add datasource provisioning for dashboards that scrape the DORA exporter separately;
- improve scale down/up resilience tests with endpoint-specific assertions;
- extend HTTP smoke checks with automatic Kubernetes service discovery and optional port-forwarding.

Safety notes:

- HTTP exporter and dashboard changes are non-destructive and can be enabled first;
- smoke checks do not mutate Kubernetes state but may need network/port-forward configuration;
- scale down/up tests are destructive, remain behind `--scale-failure-test`, are selector-scoped, and restore replicas after failure.

<a id="suggested-implementation-order"></a>

## Suggested Implementation Order

1. Add domain fields and CLI flags for Kubernetes observability options. Done.
2. Add Kubernetes JSON parsing helpers and unit tests with static fixtures. Done.
3. Add live node checks. Done.
4. Add live pod checks. Done.
5. Add deployment/service/endpoint/event checks. Done.
6. Add watch snapshots. Done.
7. Add optional metrics collection. Done.
8. Add JSON report output. Done.
9. Add observability asset generation for Prometheus/Grafana. Done.
10. Add Jenkins report artifacts. Done.
11. Add benchmark support. Done.
12. Add opt-in failure/resilience tests. Done for rollout restart and pod deletion; scale and chaos scenarios remain optional future work.
13. Add DORA report generation. Done for Jenkins artifact generation, local report aggregation, and Prometheus textfile export; HTTP exporter integration remains optional future work.
14. Add advanced observability/resilience extensions: DORA HTTP exporter, DORA Grafana panels, user-provided HTTP smoke checks, and opt-in scale failure tests are done; automatic smoke URL discovery remains next.

<a id="testing-strategy"></a>

## Testing Strategy

Unit tests:

- parse Kubernetes JSON fixtures;
- evaluate healthy/degraded nodes;
- evaluate healthy/degraded pods;
- evaluate deployment availability;
- evaluate endpoint availability;
- verify CLI flag propagation.

Integration tests:

- keep live minikube checks opt-in;
- do not require minikube or kubectl in `go test ./...`;
- use command-runner interfaces where possible so `kubectl` behavior can be mocked.
