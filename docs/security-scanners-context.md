# Kubernetes Security Scanners Context (kube-bench + kubescape)

<details>
<summary>In other languages</summary>

[Русский](security-scanners-context.ru.md) · **English** · [简体中文](security-scanners-context.zh-CN.md)

</details>

<a id="kubernetes-security-scanners-context-kube-bench--kubescape"></a>

This file captures the plan to add **opt-in, policy-extensible** Kubernetes security scanning to generated Jenkins pipelines: `kube-bench` (CIS Benchmark configuration audit) and `kubescape` (framework/posture scanning), alongside the existing `kube-hunter` integration.

No source-code changes should be made from this plan without explicit user approval for a specific stage. This file is the plan only.

<a id="goal"></a>

## Goal

- Let users optionally run `kube-bench` and/or `kubescape` from the generated pipeline, in addition to the current `kube-hunter` step.
- Make the **policy set extensible** per user needs: choose CIS benchmark targets, kubescape frameworks (nsa/mitre/cis/custom), and supply custom policy files/directories.
- Keep all new behavior opt-in and behavior-preserving by default.

<a id="current-status-checkpoint"></a>

## Current Status (checkpoint)

- Stage 1 (kube-bench): **Done & verified.**
- Stage 2 (kubescape): **Done & verified.**
- Stage 3 (runtime-awareness + harness/docs; scope refined): **Done & verified.**

Standard verification run after each stage (same workflow as the projectfs refactor): `go build ./...`, `go vet ./...`, `go test -count=1 ./...`, `gofmt -l .`, plus an empirical scenario matrix against the built binary (default off / enabled / kube-bench+kubescape combined / `--no-security` gate / backward-compat with no flags) and a Kubernetes generation regression sweep (helm/kustomize/kubernetes/docker still produce the expected commands). See the per-stage Status blocks below for specifics.

<a id="hard-constraints-from-agentsmd--do-not-violate"></a>

## Hard Constraints (from AGENTS.md — do not violate)

- `internal/domain/AGENTS.md`: domain stays **behavior-free and dependency-free**. Only add option structs/fields there; no logic.
- `internal/generator/AGENTS.md`: "Keep generated output deterministic; tests often assert string fragments." New stages/commands must be deterministic and ordered. "Escape shell commands before embedding them in Jenkins Groovy strings."
- `internal/AGENTS.md`: keep helper names concrete; concentrate filesystem side effects; `cli` validates user input.
- Backward compatibility: with no new flags, the generated Jenkinsfile must be byte-identical to today (existing `kube-hunter` behavior unchanged).

<a id="current-state-verified"></a>

## Current State (verified)

- `kube-hunter` is already generated: `shouldRunKubeHunter(config, strategy)` (security enabled + strategy in skaffold/helm/kustomize/kubernetes/docker/ docker-compose) and `getKubeHunterCommands()` (runs `aquasec/kube-hunter --pod` via `kubectl run`, captures logs, cleans up). It is appended **inside the Deploy stage** in `getDeployCommands`.
- `getArchiveArtifacts(config)` lists `pipeline-report.json`, `integration-report.json`, `benchmark-results.json`, optional `dora-report.json`, then `observability/**/*`.
- `domain.Config.Security` is currently `struct { Enabled bool }` (inline).
- CLI security wiring: `--no-security` → `cliOptions.noSecurity` → `config.Security.Enabled = !options.noSecurity` (run.go).
- Note: `kube-hunter` upstream is archived by Aqua (~2024). We keep it for backward compatibility; `kubescape` (CNCF) is the more future-proof posture scanner and is the recommended default going forward.

<a id="design-decisions"></a>

## Design Decisions

1. **Where they run.** A dedicated `Security Scan` stage (separate from Deploy), added when `KubeBench.Enabled || Kubescape.Enabled`. Placed **after Deploy** (so a cluster is available for kube-bench) and **before Publish Pipeline Report**. `kube-hunter` stays where it is (inside Deploy) to avoid changing existing output.
2. **Opt-in.** All scanners default off. They also require `Security.Enabled` (i.e. not `--no-security`), matching kube-hunter's gate.
3. **kubescape can run without a cluster** (scans manifests/charts), so it works even without `--deploy`. **kube-bench audits node/cluster config**, so it is only meaningful with a reachable cluster; the doc/help will state this and the stage will run it against the current kubectl context.
4. **Reports, not hard fails, by default.** Each scanner writes a JSON artifact; the build fails only when a threshold is configured (kubescape `--compliance-threshold`, or a kube-bench non-zero policy later). This mirrors the project's existing warning-vs-fail style.
5. **Runtime-aware defaults.** For `k3s`, default the kube-bench benchmark to a k3s-appropriate target or mark results advisory (standard CIS is noisy on k3s); kubescape runs normally on any runtime.

<a id="policy-extensibility-the-core-requirement"></a>

## Policy Extensibility (the core requirement)

- **kube-bench**: `--benchmark <name>` selects the CIS target; `--config-dir
  <dir>` / custom control YAMLs let users add or override checks. Exposed via `--kube-bench-benchmark` and `--kube-bench-config`.
- **kubescape**: multiple frameworks (`scan framework nsa,mitre,cis,...`), custom frameworks/controls via `--use-from <file>`, fail threshold via `--compliance-threshold <n>`. Exposed via `--kubescape-framework`, `--kubescape-policy`, `--kubescape-threshold`.
- **General policy pack**: a shared `--security-policy-dir <path>` that the pipeline makes available to both scanners (mounted/copied), so teams can ship one directory of org-specific policies. (Stage 3.)

<a id="planned-changes-what-and-where"></a>

## Planned Changes (what and where)

<a id="domain--internaldomainconfiggo"></a>

### Domain — `internal/domain/config.go`

Extend the inline `Config.Security` struct (no logic, DTO only):

```go
Security struct {
    Enabled   bool
    KubeBench KubeBenchOptions
    Kubescape KubescapeOptions
}

type KubeBenchOptions struct {
    Enabled   bool
    Benchmark string   // "", "cis-1.x", "k3s-..."
    ConfigDir string   // custom control directory
}

type KubescapeOptions struct {
    Enabled    bool
    Frameworks []string // nsa, mitre, cis, or custom names
    PolicyPath string   // custom framework/controls file (--use-from)
    Threshold  int      // 0 = report only; >0 = fail threshold
}
```

<a id="cli--internalclirungo"></a>

### CLI — `internal/cli/run.go`

- `cliOptions` + `pipelineFlagValues`: add `kubeBench bool`, `kubeBenchBenchmark string`, `kubeBenchConfig string`, `kubescape bool`, `kubescapeFramework string` (comma-separated), `kubescapePolicy string`, `kubescapeThreshold int`.
- `registerPipelineFlags`: register `--kube-bench`, `--kube-bench-benchmark`, `--kube-bench-config`, `--kubescape`, `--kubescape-framework`, `--kubescape-policy`, `--kubescape-threshold` (all default off/empty/0).
- `(flags) options()`: copy them into `cliOptions`.
- `buildGeneratorConfig`: set `config.Security.KubeBench.*` and `config.Security.Kubescape.*`; split `kubescapeFramework` on commas into `[]string` (trim, drop empties).
- `flagTakesValue`: add the value-taking flags (`--kube-bench-benchmark`, `--kube-bench-config`, `--kubescape-framework`, `--kubescape-policy`, `--kubescape-threshold`) so `reorderArgs` keeps their values.
- `printHelp`: document the new flags under the security section.
- Validation: keep light; allow custom benchmark/framework names (extensibility), but reject negative `--kubescape-threshold`.

<a id="generator--new-internalgeneratorsecuritygo"></a>

### Generator — new `internal/generator/security.go`

- Move existing `shouldRunKubeHunter` / `getKubeHunterCommands` here for cohesion (pure relocation, no behavior change), or leave them and add alongside.
- Add `shouldRunKubeBench(config)`, `getKubeBenchCommands(config)`, `shouldRunKubescape(config)`, `getKubescapeCommands(info, config)`, and `securityScanSteps(info, config)` building the stage body.
- `buildJenkinsfile`: after the Deploy stage and before Publish Pipeline Report, append a `Security Scan` stage when `shouldRunKubeBench || shouldRunKubescape`.
- `getArchiveArtifacts`: append `kube-bench-report.json` when kube-bench enabled, `kubescape-report.json` when kubescape enabled.
- `requiredToolsForPipeline`: add `kubescape` when kubescape enabled (runs as a local binary); kube-bench runs via `kubectl run` so it only needs `kubectl`, which K8s strategies already require — add `kubectl` if kube-bench is enabled without a K8s deploy strategy.

<a id="generated-pipeline-shape-illustrative"></a>

### Generated pipeline shape (illustrative)

kubescape (manifest scan, no cluster needed):

```
kubescape scan framework nsa,cis ./k8s --format json --output kubescape-report.json --compliance-threshold 0
```

kube-bench (container via kubectl, needs cluster):

```
kubectl delete pod kube-bench --ignore-not-found=true
kubectl run kube-bench --restart=Never --image=aquasec/kube-bench:latest -- --benchmark <b> --json | tee kube-bench-report.json
kubectl logs pod/kube-bench
kubectl delete pod kube-bench --ignore-not-found=true
```

Known limitation to document: a bare kube-bench pod cannot read host node files; full CIS node checks need a Job with hostPath mounts. Stage 3 can generate a proper Job manifest (optionally from a ConfigMap for custom policies). v1 keeps the kube-hunter-style lightweight invocation and documents this.

<a id="staged-plan"></a>

## Staged Plan

<a id="stage-1-kube-bench-opt-in-benchmark-selectable"></a>

### Stage 1: kube-bench (opt-in, benchmark-selectable)

- Domain `KubeBenchOptions`; CLI `--kube-bench`, `--kube-bench-benchmark`, `--kube-bench-config`; generator `Security Scan` stage with kube-bench commands; artifact + required tools; help text.
- Tests: flag propagation; stage present only when enabled; benchmark/config threaded into commands; default output unchanged when disabled.

Status: Done.

- Domain: `domain.KubeBenchOptions` + `Config.Security.KubeBench` and `IntegrationOptions.Security.KubeBench` (DTO-only, JSON-tagged).
- CLI: `--kube-bench`, `--kube-bench-benchmark`, `--kube-bench-config` registered, mapped through `cliOptions`/`buildGeneratorConfig`/`buildIntegrationOptions`, added to `flagTakesValue` (reorderArgs) and `printHelp`.
- Generator: new `internal/generator/security.go` with `shouldRunSecurityScan`, `getSecurityScanSteps`, `shouldRunKubeBench`, `getKubeBenchCommands`. A `Security Scan` stage is emitted after Deploy when kube-bench is enabled; `kube-bench-report.json` archived; `kubectl` added to required tools (even without deploy). Gated behind `Security.Enabled` (so `--no-security` disables).
- Integration: `TestPipeline` threads `config.Security.KubeBench`.
- Tests: `generator/security_test.go` (4 cases) + `run_test.go` CLI propagation.
- Validation green: `go build`/`vet`/`test ./...`/`gofmt -l`. Empirical (built binary): default output has no Security Scan/kube-bench (backward-compat); enabled output emits the stage with `--benchmark`/`--config-dir` threaded and the report artifact; `--no-security` suppresses it.
- Known limitation (documented): a bare kube-bench pod cannot read host node files; full CIS node checks need a Job with hostPath mounts — deferred to Stage 3.

<a id="stage-2-kubescape-frameworks-threshold-custom-policy"></a>

### Stage 2: kubescape (frameworks, threshold, custom policy)

- Domain `KubescapeOptions`; CLI `--kubescape`, `--kubescape-framework`, `--kubescape-policy`, `--kubescape-threshold`; generator kubescape commands in the same stage; artifact + `kubescape` required tool.
- Tests: framework list parsing; threshold/policy threading; manifest target resolution (k8s/ vs chart vs `.`); default output unchanged when disabled.

Status: Done.

- Domain: `domain.KubescapeOptions` + `Config.Security.Kubescape` and `IntegrationOptions.Security.Kubescape` (frameworks `[]string`, policy path, int threshold).
- CLI: `--kubescape`, `--kubescape-framework` (comma list via new `parseCommaList`), `--kubescape-policy`, `--kubescape-threshold` (int); mapped through both `buildGeneratorConfig` and `buildIntegrationOptions`; added to `flagTakesValue` and `printHelp`.
- Generator (`security.go`): `shouldRunKubescape`, `getKubescapeCommands`, `kubescapeScanTarget` (k8s/ → kubernetes/ → `.`, reusing `projectfs.PathExists`). Both scanners share the one `Security Scan` stage; `getSecurityScanSteps` now takes `info`. `kubescape-report.json` archived; `kubescape` added to required tools. Defaults to the `nsa` framework when none given.
- Integration: `TestPipeline` threads `config.Security.Kubescape`.
- Tests: 4 generator cases + CLI propagation (comma list + threshold via reorderArgs).
- Validation green: `go build`/`vet`/`test ./...`/`gofmt -l`. Empirical (binary): default nsa + `.` target; frameworks/policy/threshold all threaded; k8s/ target detected; kube-bench + kubescape coexist in one stage; backward-compat (no stage without flags) and `--no-security` gate confirmed.

<a id="stage-3-policy-extensibility--runtime-awareness--docs"></a>

### Stage 3: policy extensibility + runtime-awareness + docs

- Shared `--security-policy-dir`; kube-bench ConfigMap/Job generation for custom controls; k3s-aware benchmark default / advisory marking.
- Update `README.md`, `K3S_IOT_SETUP.md`, `Jenkinsfile.*.example`, and `scripts/check-pipeline-on-project.sh` (forward new flags).
- Tests + scenario matrix.

Status: Done (scope refined for honesty / low risk).

Implemented:

- k3s-aware kube-bench: `getKubeBenchCommands` emits an advisory `echo` when the runtime is `k3s` and no explicit `--kube-bench-benchmark` is set (standard CIS is noisy on k3s). Covered by `TestGenerateJenkinsKubeBenchK3sAddsAdvisory`.
- Harness: `scripts/check-pipeline-on-project.sh` accepts and forwards all seven scanner flags to `generate` and `test-pipeline` via a new `append_security_scanner_flags` nameref helper.
- Docs: `README.md` rewritten (was an empty placeholder) with a security section; `K3S_IOT_SETUP.md` gained a "Security Scanning" section.

Deliberately deferred / dropped (with rationale):

- `--security-policy-dir` (single shared flag): **dropped.** The two scanners use different policy formats — kube-bench takes a directory (`--config-dir`), kubescape takes a file (`--use-from`) — so one shared flag has no clean cross-tool mapping. Per-tool flags (`--kube-bench-config`, `--kubescape-policy`, `--kubescape-framework`) already deliver the extensibility, so a shared flag would add confusion without value.
- kube-bench Job + ConfigMap generation for custom controls / host node files: **deferred as documented future work.** Emitting a privileged Job manifest with hostPath/ConfigMap volumes as YAML-heredoc inside Groovy is fragile and clashes with the "keep generated output deterministic / escape shell" generator rules. The bare-pod limitation is documented in README and K3S_IOT_SETUP instead.
- `Jenkinsfile.*.example`: left unchanged; usage is covered by README and the K3S_IOT_SETUP security section.

Validation: `go build`/`vet`/`test -count=1 ./...`/`gofmt -l` clean; `bash -n` on the script; empirical k3s-advisory present/absent and end-to-end harness run with `--kube-bench`/`--kubescape` producing the Security Scan stage.

<a id="validation-every-stage"></a>

## Validation (every stage)

- `go build ./...`, `go vet ./...`, `go test ./...`, `gofmt -l .` all clean.
- Generator fragment tests: assert the `Security Scan` stage and commands appear only when enabled, and that a no-flags Jenkinsfile is unchanged.
- Scenario matrix via the built binary (like the projectfs verification): helm/ kustomize/k8s × runtimes × scanners on/off.

<a id="backward-compatibility-guarantee"></a>

## Backward-Compatibility Guarantee

With none of the new flags set, `GeneratePipeline` output and required tools must be identical to current behavior. A regression test will assert that a generated Jenkinsfile without security-scanner flags contains no `kube-bench`/`kubescape` references and no `Security Scan` stage.

<a id="approval-rule"></a>

## Approval Rule

No code changes should be made from this context until the user approves a specific stage. Start with Stage 1 only.
