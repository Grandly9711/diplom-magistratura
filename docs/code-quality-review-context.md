# Code Quality Review Context

<details>
<summary>In other languages</summary>

[Русский](code-quality-review-context.ru.md) · **English** · [简体中文](code-quality-review-context.zh-CN.md)

</details>

<a id="code-quality-review-context"></a>

This file captures a review of the current implementation after adding Kubernetes integration checks, observability assets, DORA reporting, resilience tests, smoke checks, and demo scripts.

No source-code changes should be made from this plan without explicit user approval.

<a id="review-goals"></a>

## Review Goals

- Find likely bugs and fragile behavior.
- Identify duplicated code and overgrown functions.
- Mark code that looks too ad hoc or "written just to pass the moment".
- Propose compact, concrete refactors.
- Keep the working behavior intact unless a bug fix requires a behavior change.

<a id="highest-priority-findings"></a>

## Highest Priority Findings

<a id="1-cli-parsing-is-too-broad-and-duplicated"></a>

### 1. CLI parsing is too broad and duplicated

Files:

- `internal/cli/run.go`

Current symptoms:

- `Run` defines all flags for every command even when a command does not use them.
- Mapping from flags into `domain.Config` and `domain.IntegrationOptions` is repeated line by line.
- `report-dora` and `serve-dora` are special-cased after parsing a large shared flag set.
- `flagTakesValue` is a manual list that must be updated every time a string flag is added.

Risk:

- New flags are easy to forget in one of the mappings.
- Command-specific validation is unclear.
- The file will keep growing and become harder to test.

Proposed change:

- Split command handling into smaller functions:
  - `runAnalyzeCommand(args []string) int`
  - `runGenerateCommand(args []string) int`
  - `runTestPipelineCommand(args []string) int`
  - `runReportDORACommand(args []string) int`
  - `runServeDORACommand(args []string) int`
- Introduce small helper structs for parsed flags:
  - `pipelineFlags`
  - `kubernetesFlags`
  - `observabilityFlags`
- Add conversion helpers:
  - `toGeneratorConfig(flags pipelineFlags) domain.Config`
  - `toIntegrationOptions(flags pipelineFlags) domain.IntegrationOptions`
- Remove or reduce `reorderArgs` if command-specific parsing can accept the current CLI shape cleanly.

Suggested order:

1. Extract only mapping helpers first.
2. Keep tests green.
3. Split command parsers after mapping duplication is gone.

Status:

- Done.
- `Run` now dispatches to command-specific handlers: `runAnalyzeCommand`, `runGenerateCommand`, `runTestPipelineCommand`, `runReportDORACommand`, and `runServeDORACommand`.
- Pipeline commands share `registerPipelineFlags`, while DORA/exporter commands register only their own flags.
- `report-dora` and `serve-dora` no longer parse unrelated pipeline/Kubernetes flags.
- Existing path validation and Jenkins-only platform validation are kept for project pipeline commands.

<a id="2-scale-downup-recovery-check-can-pass-too-loosely"></a>

### 2. Scale down/up recovery check can pass too loosely

Files:

- `internal/integration/kubernetes_resilience.go`

Current symptoms:

- `waitForKubernetesScaleDown` treats either `AvailableDeployments == 0` or `ReadyPods == 0` as enough.
- It does not verify that the selected deployment specifically reached zero replicas.
- It uses aggregate snapshot counters, so another degraded workload in the namespace can affect the result.

Risk:

- A scale failure test may pass because some unrelated pod/deployment is down.
- In namespaces with multiple workloads, the result may be misleading.

Proposed change:

- Add selected deployment identity into the scale check.
- Collect deployment-specific state for the selected deployment.
- Prefer `kubectl rollout status deployment/<name>` after restore.
- Optionally verify service endpoints for the selected service when a service selector is available.

Suggested order:

1. Keep current public flag behavior.
2. Add helper that reads one deployment by name.
3. Update tests to include unrelated degraded objects and prove the selected deployment drives the result.

<a id="3-generated-jenkins-json-reports-are-fragile-shell-strings"></a>

### 3. Generated Jenkins JSON reports are fragile shell strings

Files:

- `internal/generator/generator.go`

Current symptoms:

- `getPipelineReportCommands` and `getDORAReportCommands` build JSON using shell `printf`.
- Values from Jenkins environment variables are inserted into JSON without JSON escaping.
- `jsonValue` trims quotes from a marshaled value, which is easy to misuse for values with backslashes or quotes.

Risk:

- A branch name containing quotes, backslashes, or newlines can produce invalid JSON.
- The code looks compact but is fragile.

Proposed change:

- Generate reports using a small shell-safe helper block.
- Prefer `cat > file <<'JSON'` only for static fields, then use a tool when available.
- Since Jenkins agents may not always have `jq`, the practical safer option is:
  - write key/value lines with escaped shell variables;
  - or generate reports from `pipeline-tool` itself in a later command.

Short-term fix:

- Add tests for branch/build env values containing quotes.
- Replace `jsonValue` with clearer `jsonStringLiteral` behavior if it remains needed.

Better long-term fix:

- Add a `pipeline-tool write-report` style command and call it from Jenkinsfile.

Status:

- Done for the immediate fragile-shell issue.
- `pipeline-report.json` and `dora-report.json` are now written from Jenkins Groovy `script` blocks with `groovy.json.JsonOutput.toJson(report)`.
- `benchmark-results.json` is also written from a Jenkins Groovy `script` block after the benchmark shell command runs.
- The generated pipeline no longer builds those JSON files with shell `printf`.
- Tests now check for `JsonOutput`/`writeFile` and guard against the old shell `printf` JSON pattern.

<a id="4-scriptscheck-pipeline-on-projectsh-is-now-too-large"></a>

### 4. `scripts/check-pipeline-on-project.sh` is now too large

Files:

- `scripts/check-pipeline-on-project.sh`

Current symptoms:

- Many global variables.
- Many boolean flags drive a long imperative flow.
- Command assembly for `generate`, `test-pipeline`, and DORA aggregation is scattered.
- The script is doing local language smoke tests, minikube deploy, Kubernetes service integration, pipeline-tool integration, and DORA export in one file.

Risk:

- Hard to reason about interactions between flags.
- Easy to introduce accidental side effects, especially around destructive checks.
- Hard to test beyond `bash -n`.

Proposed change:

- Keep the script as the entrypoint, but extract command builders:
  - `build_generate_command`
  - `build_test_pipeline_command`
  - `build_dora_command`
- Add `print_command` helper for consistent command echoing.
- Group globals into clearly named sections.
- Add guardrails:
  - fail early if `--scale-failure-test` is used without `--selector`;
  - warn if `--failure-tests` is used without `--run-kubernetes`;
  - avoid running DORA aggregation on directories that do not contain any `dora-report.json`.

Do not split into multiple scripts yet unless the file keeps growing.

<a id="medium-priority-findings"></a>

## Medium Priority Findings

<a id="41-kubernetes-runtime-was-minikube-only"></a>

### 4.1 Kubernetes runtime was minikube-only

Files:

- `internal/cli/run.go`
- `internal/generator/generator.go`
- `internal/integration/integration.go`
- `scripts/check-pipeline-on-project.sh`

Current symptoms:

- Generated Jenkinsfiles assumed `minikube` for Kubernetes bootstrap and local image loading.
- Live Kubernetes integration checks required `minikube` even when the target cluster could be `k3s` or any existing kubectl context.

Status:

- Done for `k3s` and generic external clusters.
- CLI and scripts now accept `--kubernetes-runtime minikube|k3s|external`.
- `minikube` keeps the existing start/update-context behavior. (replaced with 29.09.2026: M0.2 uses --keep-context and explicit --context; update-context removed)
- `k3s` and `external` use the current `kubectl` context and do not try to start cluster services.
- Generated Jenkinsfiles for `k3s` avoid `minikube docker-env` and use `docker build` plus opt-in/controlled `docker push` behavior through `KUBERNETES_IMAGE_PUSH`.

Implementation details:

- `domain.KubernetesOptions` now has `Runtime`, and `domain.KubernetesReport` includes `runtime` in JSON reports.
- `domain.Config.Deployment` now has `KubernetesRuntime`, so the generator can decide how to bootstrap and build images.
- Runtime constants live in `internal/domain/kubernetes.go`:
  - `minikube`
  - `k3s`
  - `external`
- `internal/cli/run.go` validates `--kubernetes-runtime` for `generate` and `test-pipeline`.
- `internal/integration/integration.go` resolves runtime from options first, then `KUBERNETES_RUNTIME`, then defaults to `minikube`.
- For `minikube`, integration checks still require `minikube` and `kubectl`, then run `minikube status/start/update-context`. (replaced with 29.09.2026: M0.2 uses --keep-context and explicit --context; update-context removed)
- For `k3s` and `external`, integration checks require only `kubectl`, then verify `kubectl config current-context` and `kubectl cluster-info`.
- `internal/generator/generator.go` keeps `Ensure Minikube Cluster` for minikube and generates `Ensure Kubernetes Cluster` for `k3s`/`external`.
- For `k3s`/`external`, generated Docker deployment commands use:
  - `docker build -t <image>:latest .`
  - `docker push <image>:latest` when `KUBERNETES_IMAGE_PUSH` is not set to `false`
  - `kubectl create deployment ... --dry-run=client -o yaml | kubectl apply -f -`
- `scripts/check-pipeline-on-project.sh` validates and forwards `--kubernetes-runtime` to both `generate` and `test-pipeline`.
- Tests cover CLI parsing, unsupported runtime rejection, report runtime serialization, k3s tool requirements, and k3s Jenkinsfile generation.

Known limitation:

- The program does not install or start `k3s`; this is intentional for IoT/edge devices because starting system services would require host privileges.
- The `k3s` path assumes the current `kubectl` context can reach the cluster, usually via `KUBECONFIG=/etc/rancher/k3s/k3s.yaml` or a copied kubeconfig.
- Image delivery for `k3s` currently assumes a registry reachable by the cluster. A future improvement could add explicit strategies such as `registry`, `ctr-import`, or `skip-build`.

<a id="5-integration-live-check-has-hard-coded-minikube-resources"></a>

### 5. Integration live check has hard-coded minikube resources

Files:

- `internal/integration/integration.go`

Current symptoms:

- `minikube start` uses hard-coded driver, CPU, memory, and disk size.
- These values differ from script-level environment overrides.

Risk:

- CLI behavior and script behavior drift.
- Users with constrained machines may fail live checks even if their script config would work.

Proposed change:

- Add optional Kubernetes/minikube fields:
  - driver
  - cpus
  - memory
  - disk size
  - profile
- Or read the same environment variables already used by scripts:
  - `MINIKUBE_DRIVER`
  - `MINIKUBE_CPUS`
  - `MINIKUBE_MEMORY`
  - `MINIKUBE_DISK_SIZE`
  - `MINIKUBE_PROFILE`

Status:

- Done using environment variables.
- `internal/integration/integration.go` now reads `MINIKUBE_PROFILE`, `MINIKUBE_DRIVER`, `MINIKUBE_CPUS`, `MINIKUBE_MEMORY`, and `MINIKUBE_DISK_SIZE`.
- Defaults remain `minikube`, `docker`, `2`, `4096`, and `10g`.
- Live checks now use the selected profile for `minikube status`, `minikube start`, and `minikube update-context`. (replaced with 29.09.2026: M0.2 uses --keep-context and explicit --context; update-context removed)
- Follow-up drift is also fixed: generated Jenkinsfiles and root `minikube.sh` now use `MINIKUBE_PROFILE` instead of assuming the `minikube` profile.

<a id="6-tool-availability-detection-is-substring-based"></a>

### 6. Tool availability detection is substring-based

Files:

- `internal/integration/integration.go`

Current symptoms:

- Required tools are inferred by checking if the Jenkinsfile contains strings like `tool + " "` or `command -v tool`.

Risk:

- False positives and false negatives are possible.
- Adding generated commands changes tool-check behavior implicitly.

Proposed change:

- Have generator return or expose required tool metadata.
- Short-term: centralize tool detection patterns in one helper with tests.

Status:

- Done.
- `internal/integration/integration.go` now centralizes detection in `requiredToolsFromContent` and `commandReferenced`.
- Tool detection now uses command-boundary matching instead of direct substring checks.
- Tests cover real command references and substring-only false positives such as `helmfile` and `dockerized`.
- `domain.PipelineResult` now includes `required_tools`.
- `internal/generator/generator.go` fills `required_tools` for generated Jenkins pipelines.
- `internal/integration/integration.go` now prefers generator metadata and keeps content detection only as a fallback.

<a id="7-observability-assets-are-raw-jsonyaml-strings"></a>

### 7. Observability assets are raw JSON/YAML strings

Files:

- `internal/generator/observability.go`

Current symptoms:

- Grafana dashboards and Prometheus rules are hand-written strings.
- Tests only verify valid JSON for dashboards and string fragments for some panels.

Risk:

- Easy to break JSON/YAML by editing.
- Hard to reuse common dashboard panel construction.

Proposed change:

- For Grafana dashboards, use Go structs and `json.MarshalIndent`.
- For Prometheus YAML, either keep static strings or use small templates.
- Keep generated output stable with focused tests.

Status:

- Done for Grafana dashboards.
- `kubernetes-overview.json` and `pipeline-observability.json` are now generated from Go structs with `json.MarshalIndent`.
- Prometheus YAML and Markdown notes remain static strings for now because they are short and mostly prose/config snippets.

<a id="8-dora-aggregation-has-simple-but-debatable-semantics"></a>

### 8. DORA aggregation has simple but debatable semantics

Files:

- `internal/dora/dora.go`

Current symptoms:

- `failed_deployments` increments when status is `failed` or rollback is true.
- Lead time uses build start instead of commit timestamp.
- Deployment frequency returns `successful` when fewer than two timestamps exist.

Risk:

- Metrics are acceptable for a starter demo, but should be documented as approximations.
- Users may interpret them as strict DORA definitions.

Proposed change:

- Add explicit `Approximation` or notes in report output/docs.
- Consider adding source fields:
  - `lead_time_source: build_started_at`
  - `frequency_window_days`
- Later, support commit timestamps when available.

Status:

- Done for explicit starter semantics.
- `DORAMetricsReport` now includes `approximation`, `lead_time_source`, `frequency_window_days`, and `notes`.
- Prometheus output now includes `pipeline_tool_dora_info` with labels that describe approximation semantics.
- CLI summary prints approximation/source/window metadata.
- Generated DORA notes now state that current aggregation is an approximation.

<a id="low-priority--cleanup-findings"></a>

## Low Priority / Cleanup Findings

<a id="9-repeated-stage-append-pattern-in-jenkins-generator"></a>

### 9. Repeated "stage append" pattern in Jenkins generator

Files:

- `internal/generator/generator.go`

Current symptoms:

- Each Jenkins stage is manually appended line by line.

Proposed change:

- Add helper:
  - `appendStage(lines []string, name string, commands []string) []string`
  - optional `appendStageWithWhen`

Benefit:

- Less visual noise.
- Easier to add new stages without copy-paste.

<a id="10-domain-types-are-becoming-a-catch-all"></a>

### 10. Domain types are becoming a catch-all

Files:

- `internal/domain/project.go`
- `internal/domain/config.go`
- `internal/domain/integration.go`
- `internal/domain/kubernetes.go`
- `internal/domain/dora.go`

Current symptoms:

- Project analysis DTOs, generator config, integration config, Kubernetes report structs, resilience structs, and DORA structs all live in one file.

Proposed change:

- Split into files inside the same package:
  - `project.go`
  - `config.go`
  - `integration.go`
  - `kubernetes.go`
  - `dora.go`

No behavior change.

Status:

- Done.
- The former catch-all `internal/domain/types.go` was split into focused files inside the same `domain` package.
- Type names, JSON tags, and package-level API were intentionally left unchanged.

<a id="11-script-and-cli-use-different-names-for-similar-concepts"></a>

### 11. Script and CLI use different names for similar concepts

Examples:

- script: `--run-kubernetes`
- CLI: `--run-kubernetes-checks`
- script: `--dora-prometheus`
- CLI: `--prometheus-output`

Proposed change:

- Keep backward compatibility, but align documentation and consider aliases.

Status:

- Done with backward-compatible aliases.
- CLI now accepts `--run-kubernetes` as an alias for `--run-kubernetes-checks`.
- CLI now accepts `--dora-prometheus` as an alias for `--prometheus-output`.
- `scripts/check-pipeline-on-project.sh` now accepts `--run-kubernetes-checks` as an alias for `--run-kubernetes`.
- `scripts/check-pipeline-on-project.sh` now accepts `--prometheus-output` as an alias for `--dora-prometheus`.

<a id="suggested-refactor-plan"></a>

## Suggested Refactor Plan

<a id="step-1-safety-fixes-only"></a>

### Step 1: Safety fixes only

Before broad cleanup, fix behavior that can mislead or surprise:

1. Tighten scale down/up verification to selected deployment.
2. Add guardrails in `check-pipeline-on-project.sh` for destructive flags.
3. Add tests for Jenkins JSON report escaping.

<a id="step-2-reduce-duplication"></a>

### Step 2: Reduce duplication

1. Extract CLI flag-to-config mapping helpers.
2. Extract Jenkins stage-building helpers.
3. Extract script command builders.

Status:

- CLI flag-to-config mapping helpers are done.
- `internal/cli/run.go` now collects parsed flags into `cliOptions`.
- Generator and integration options are built through `buildGeneratorConfig`, `buildIntegrationOptions`, and `buildObservabilityOptions`.
- Command behavior and flag names were intentionally left unchanged.
- Jenkins stage-building helpers are done.
- `internal/generator/generator.go` now uses `appendJenkinsStage` instead of repeated manual stage block appends.
- Generated Jenkinsfile behavior was intentionally left unchanged.
- Script command builders are done.
- `scripts/check-pipeline-on-project.sh` now builds `generate`, `test-pipeline`, and DORA aggregation commands through `build_generate_command`, `build_test_pipeline_command`, and `build_dora_command`.
- Command printing now goes through one `print_command` helper.
- Script behavior and flag names were intentionally left unchanged.

<a id="step-3-improve-generated-assets"></a>

### Step 3: Improve generated assets

1. Move Grafana dashboard generation from raw strings to structs.
2. Add clearer DORA approximation fields/docs.
3. Optional: add a generated Prometheus scrape config for `serve-dora`.

Status:

- Done.
- Grafana dashboard generation now uses structs and `json.MarshalIndent`.
- DORA approximation fields/docs are included in JSON, CLI, Prometheus metadata, and generated notes.
- `observability/prometheus/dora-exporter-scrape.yml` is generated when Prometheus and DORA observability are enabled, including the `pipeline-tool serve-dora` scrape target example.

<a id="proposed-first-change-batch"></a>

## Proposed First Change Batch

If approved, the first code change should be small and low-risk:

1. Add guardrails in `scripts/check-pipeline-on-project.sh`:
   - fail if `--scale-failure-test` is used without `--selector`;
   - fail if `--failure-tests` is used without `--run-kubernetes`;
   - warn if `--dora` aggregation input has no `dora-report.json`.
2. Add tests or shell validation where practical:
   - `bash -n scripts/check-pipeline-on-project.sh`;
   - keep `go test ./...`.

Reason:

- It reduces risk around destructive operations.
- It does not change core Go behavior.
- It is easier to review before larger refactors.

Status:

- Done.
- `--failure-tests` now requires explicit `--run-kubernetes`.
- `--scale-failure-test` now requires explicit `--failure-tests`.
- `--scale-failure-test` now requires `--selector <selector>`.
- DORA aggregation warns when the input directory has no `dora-report.json`.
- Go implementation and Kubernetes logic were intentionally left unchanged in this batch.
- Scale down/up verification now reads the selected `deployment/<name>` state instead of relying on aggregate namespace snapshot counters.

Validation:

- Run `bash -n scripts/check-pipeline-on-project.sh`.
- Run `go test ./...`.
- Check error paths for dangerous flag combinations before any build or cluster action starts.

<a id="approval-rule"></a>

## Approval Rule

No code changes should be made from this context until the user approves a specific batch.
