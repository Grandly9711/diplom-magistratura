# Architecture of pipeline-tool

<details>
<summary>In other languages</summary>

[Русский](architecture.md) · **English** · [简体中文](architecture.zh-CN.md)

</details>

<a id="архитектура-pipeline-tool"></a>

A document to understand and protect the code. Describes what the program consists of, how the data goes, and why key decisions are made. This is a working note - rewrite in your own words under the text of the diploma.

<a id="1-что-делает-программа"></a>

## 1. What the program does

CLI on Go: analyzes the project, generates a Jenkins-pipeline (declarative, Groovy), can deposit in Kubernetes (minikube, k3s, external), check the status of the cluster through kubectl, add observability-assets, count DORA-metrics and run optional security scans.

The entry point is very simple:

```
main.go -> cli.Run(os.Args) -> os.Exit(код)
```

All logic is in the `internal/` packages. There are no external dependencies: `go.mod` without the `require` block, only the standard library. Volume: ~ 4900 lines of code, ~ 3200 lines of tests, 132 test functions.

<a id="2-пакеты-и-зона-ответственности"></a>

## 2. Packages and responsibility

| Package | What's in charge? |
|-------|-----------------|
| `domain` | Data types only. There's no behavior or addiction. |
| `analyzer` | Defines the language, framework, structure, complexity of the project. Just reading files. |
| `projectfs` | General File System Sample Functions (read-only) |
| `generator` | Builds Jenkinsfile text and related files. |
| `integration` | Generates the pipeline and checks it + the status of the cluster. |
| `k8sruntime` | Selection and validation of runtime: minikube / k3s / external. |
| `dora` | DORA aggregation - metrics and exports to Prometheus. |
| `cli` | Flag analysis, command dispatching, result output. |

<a id="domain"></a>

### domain
Pure data model: `ProjectInfo`, `Config`, `PipelineResult`, `IntegrationOptions`/`IntegrationReport`, `KubernetesOptions`/`KubernetesSnapshot`, `DORAEvent`/`DORAMetricsReport`, observability and scanner options, runtime constants. No logic – so the package does not create import cycles and serves as a single source of truth about structures.

<a id="analyzer"></a>

### analyzer
`Detect(path) ProjectInfo` reads token files (`package.json`, `requirements.txt`, `pom.xml`, `go.mod`, `composer.json`, `*.csproj`) and determines the language, framework, type, dependencies, structure (monorepo, microservices, dockerized), availability of tests, build tools and depletion strategies. `GetRecommendations` provides textual advice. The package doesn't write anything to the disc.

<a id="projectfs"></a>

### projectfs
Small read-only functions: `PathExists`, `HasHelmChart`, `HasKustomize`, `HasPackageScript`, `DetectAutomationTool`, etc. It was made separately because the same checks were needed in both `analyzer` and `generator` – the duplication was removed into one package.

<a id="generator"></a>

### generator
`GeneratePipeline(info, config) PipelineResult` collects Jenkinsfile as strings. Stages: Build, Test (when there are tests), Deploy, Security Scan Deploy strategies: skaffold, helm, kustomize, kubernetes, docker-compose (via kompose), docker. kube-hunter is connected to the depot; optionally kube-bench and kubescape (`security.go`). Observability and DORA steps, a list of artifacts and required tools are considered here. The output is deterministic – the same input gives the same text.

<a id="integration"></a>

### integration
`TestPipeline(path, options) IntegrationReport`:
1. `analyzer.Detect` -> `generator.GeneratePipeline` -> reads the finished Jenkinsfile back
2. static text checks (there are `pipeline {`, Build stage, Deploy stage, `kubectl` calls, etc.)
3. Checking the availability of tools (`exec.LookPath`);
4. live cluster checks: snapshot state via `kubectl ... -o json` (`kubernetes.go`), metrics (`kubernetes_metrics.go`), events and logs (`kubernetes_diagnostics.go`), resilience tests (`kubernetes_resilience.go`), HTTP smoke (`kubernetes_smoke.go`).

<a id="k8sruntime"></a>

### k8sruntime
`Resolve`/`ResolveStrict`/`IsSupported`. By default, minikube can be set with a flag or variable `KUBERNETES_RUNTIME`. Unknown runtime in strict mode makes an error.

<a id="dora"></a>

### dora
`Aggregate(dir)` bypasses `dora-report.json` files, counts deployment frequency, lead time, change failure rate, MTTR. `PrometheusText` gives the text in Prometheus format, `Serve` raises HTTP-endpoint `/metrics`. The metrics are marked as approximate (`approximation: true`), which is honestly reflected in the report’s notes.

<a id="cli"></a>

### cli
Flag analysis, five teams: `analyze`, `generate`, `test-pipeline`, `report-dora`, `serve-dora`. Collects `Config` and `IntegrationOptions`, prints the result.

<a id="3-направление-зависимостей"></a>

## 3. Direction of dependencies

```
cli ──> analyzer, generator, integration, dora, k8sruntime
integration ──> analyzer, generator, k8sruntime
generator ──> projectfs
analyzer ──> projectfs
все ──> domain
domain ──> (ничего)
```

The graph is acyclic, `domain` at the bottom. This gives a clear rule: the data flows upwards, the behavior outwards `domain` does not penetrate.

<a id="4-ключевые-решения-и-почему-так"></a>

## 4. Key Solutions and Why

1. **Just the standard library.** There are no external dependencies in `go.mod`. Pros: trivial assembly, no supply chain, nothing to update and audit. Minus: Some things (kubectl debriefing) are done by hand.

2. **`domain` is type only.** No import out, no cycles, the generator remains deterministic, the data structures are described in one place.

3. **Kubernetes via `kubectl`+ parsing JSON, not client-go.** does not drag a huge dependency, working with any current context and version of kubectl, the logic is simple. Fee: You need an installed kubectl, and we depend on the format of its output (see bug below).

4. **Jenkinsfile is assembled in strings deterministically.** There is no template as a dependency; output is reproduced and verified in tests by row comparison. Backward Compatibility: Without the new flags, Jenkinsfile’s text is unchanged.

5. **`projectfs` was removed due to duplication.** `analyzer` and `generator` did the same FS checks - assembled in one package to avoid parting.

6. **Tested stitches.** The collection of snapshot cluster takes the function-collector - static JSON - fixture are substituted in tests, the cluster is not needed.

7. **`run` and `runOutput` are separated.** `run` uses `CombinedOutput` (only success/error and error text required). `runOutput` isolates the stdout because its output is parsed as JSON. Details are in `docs/testing.md`.

<a id="5-возможные-вопросы-на-защите"></a>

## 5. Possible issues on the defence

- **Why not client-go?** See 3 solution: fewer dependencies, works with any kubectl context, easier to explain; minus - dependence on kubectl and output format.
- **Why are string generation rather than templates?** Determinism and testability without external template library (4 solution).
- **How to test Kubernetes logic without a cluster?** via collector functions and JSON - fixture (6 solution); plus real run on minikube.
- **Why are DORA metrics “approximate”?** Lead time is counted from `build_started_at`, not Commit time (not yet written); this is clearly stated in the report notes. An honest limitation, not a mistake.
- **Where are the side effects (file recording)?** Concentrated in `generator` (pipeline record) and `integration` (report record) `analyzer` and `projectfs` are just reading.
- **Known limitations of the Java analyzer.** Dependencies from `pom.xml` are not yet understood, so the complexity of a Spring project can be defined as low. Dockerfile inside the subdirectory (`docker/`) is not always visible. This is honestly called a limitation and direction of improvement.
