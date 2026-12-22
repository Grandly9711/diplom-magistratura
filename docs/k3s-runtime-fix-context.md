# K3s Runtime Fix Context

<details>
<summary>In other languages</summary>

[Русский](k3s-runtime-fix-context.ru.md) · **English** · [简体中文](k3s-runtime-fix-context.zh-CN.md)

</details>

<a id="k3s-runtime-fix-context"></a>

This file captures the next staged fixes for Kubernetes runtime support after adding `--kubernetes-runtime minikube|k3s|external`.

No Go/Bash source changes should be made from this context without explicit approval for the specific batch.

<a id="current-goal"></a>

## Current Goal

Make `k3s` support reliable for IoT and single-board-device deployments without rewriting the program.

The intended behavior:

- `minikube` remains the default local/demo runtime.
- `k3s` uses an existing `kubectl` context and does not install or start host services.
- `external` uses an existing `kubectl` context for any non-minikube cluster.
- Generated Jenkinsfiles for `k3s` should not contain `minikube docker-env`.
- Image delivery for `k3s` must be explicit enough that generated pipelines do not fail with an accidental `docker push myapp:latest`.

<a id="current-implementation-summary"></a>

## Current Implementation Summary

Added so far:

- `domain.KubernetesOptions.Runtime`
- `domain.KubernetesReport.Runtime`
- `domain.Config.Deployment.KubernetesRuntime`
- runtime constants in `internal/domain/kubernetes.go`
- CLI flag `--kubernetes-runtime`
- script flag `--kubernetes-runtime`
- generator branch for `minikube` vs `k3s`/`external`
- integration branch for `minikube` startup vs current `kubectl` context

<a id="problems-found-during-review"></a>

## Problems Found During Review

<a id="1-cli-default-blocks-kubernetes_runtime"></a>

### 1. CLI default blocks `KUBERNETES_RUNTIME`

File:

- `internal/cli/run.go`

Current code:

- `--kubernetes-runtime` is registered with default value `minikube`.
- `buildGeneratorConfig` and `buildIntegrationOptions` always pass that value into domain config/options.

Risk:

- `KUBERNETES_RUNTIME=k3s pipeline-tool ...` still behaves as `minikube` unless the user also passes `--kubernetes-runtime k3s`.

Planned fix:

- Change the CLI flag default from `minikube` to empty string.
- Keep help text saying the effective default is `minikube`.
- Let runtime resolution follow: explicit flag -> `KUBERNETES_RUNTIME` env -> `minikube`.

Tests to add/update:

- CLI flags default to empty runtime.
- `KUBERNETES_RUNTIME=k3s` affects generated/integration behavior when the flag is omitted.

<a id="2-runtime-validation-duplicates-string-literals"></a>

### 2. Runtime validation duplicates string literals

Files:

- `internal/cli/run.go`
- `internal/generator/generator.go`
- `scripts/check-pipeline-on-project.sh`

Current code:

- Runtime values are validated with repeated string literals.

Risk:

- Adding another runtime later, such as `microk8s`, can update one place and miss another.

Planned fix:

- Use `domain.KubernetesRuntimeMinikube`, `domain.KubernetesRuntimeK3s`, and `domain.KubernetesRuntimeExternal` in Go validation.
- Keep the Bash script as explicit strings for now, but keep the validation block close to command-building.

Tests to add/update:

- Unsupported runtime still fails in CLI and generator.
- Existing runtime tests continue to pass.

<a id="3-k3s-image-push-is-too-optimistic"></a>

### 3. K3s image push is too optimistic

File:

- `internal/generator/generator.go`

Current code:

- For `k3s`/`external`, generated Docker commands are:
  - `docker build -t <image>:latest .`
  - `docker push <image>:latest` unless `KUBERNETES_IMAGE_PUSH=false`

Risk:

- If no `--image` is passed, the default image is `myapp`.
- `docker push myapp:latest` is usually invalid or unintended.
- A generated pipeline can fail even though the Kubernetes runtime support itself is working.

Planned fix:

- For `k3s`/`external` with Docker build commands, require an explicit image that looks registry-qualified.
- Conservative check:
  - allow images whose first path segment contains `.` or `:`, such as `registry.local/app`, `localhost:5000/app`, `10.0.0.5:5000/app`;
  - optionally allow explicit Docker Hub namespace images such as `org/app`, but prefer registry-qualified for IoT/k3s.
- If the image is missing or too vague, return a generation error explaining that `k3s` requires a registry-reachable image or `KUBERNETES_IMAGE_PUSH=false` plus manual image availability.

Tests to add/update:

- `GeneratePipeline` rejects `--kubernetes-runtime k3s --deploy --deploy-strategy docker` without a registry-qualified image.
- `GeneratePipeline` accepts `registry.local/demo/app`.
- Existing minikube default image behavior remains unchanged.

Open design choice:

- Whether to support a first-class `--image-delivery registry|skip-push|ctr-import` option now or defer it.
- Recommended for this batch: defer it, keep a focused validation/error.

<a id="4-required-tool-metadata-can-over-require-docker"></a>

### 4. Required tool metadata can over-require Docker

File:

- `internal/generator/generator.go`

Current code:

- For `k3s`/`external`, non-`docker-compose` Kubernetes strategies usually add `docker` to `RequiredTools`.
- Actual Docker build commands are only generated when a Dockerfile is present.

Risk:

- `--check-tools` may fail on a Helm/Kustomize deploy that does not build an image.

Planned fix:

- Add `requiresDockerBuild(info, config)` or reuse the Dockerfile/structure check.
- Add `docker` to required tools only when generated commands include Docker build/push.
- Keep `docker` required for minikube bootstrap because the current minikube default driver is Docker.

Tests to add/update:

- Helm chart without Dockerfile on `k3s` requires `kubectl` and `helm`, not `docker`.
- Docker strategy on `k3s` requires `kubectl` and `docker`.
- Minikube Kubernetes deploy still requires `minikube`, `kubectl`, and `docker`.

<a id="5-runtime-resolution-is-duplicated"></a>

### 5. Runtime resolution is duplicated

Files:

- `internal/generator/generator.go`
- `internal/integration/integration.go`

Current code:

- Both packages contain a local `kubernetesRuntime` helper.

Risk:

- Fallback behavior can drift.
- The duplicated name is fine locally, but the logic should stay identical.

Planned fix:

- Do not add behavior to `internal/domain`, because `internal/domain/AGENTS.md` says the package should stay free of behavior.
- Add a small `internal/k8sruntime` helper package instead.
- Keep runtime constants in `domain`.
- `generator`, `integration`, and `cli` use the same helper for support checks and runtime resolution.

Tests to add/update:

- Helper-package tests for supported, empty, env, and unknown runtime normalization.
- Generator/integration tests continue to validate behavior, not duplicate normalization internals.

<a id="proposed-staged-fix-plan"></a>

## Proposed Staged Fix Plan

<a id="stage-1-runtime-fallback-and-constants"></a>

### Stage 1: Runtime fallback and constants

Change:

- CLI flag default becomes empty string.
- Go validation uses domain runtime constants.
- Keep effective default as `minikube`.

Status:

- Done.
- `--kubernetes-runtime` now defaults to an empty value in CLI parsing.
- Runtime resolution can now use explicit flag -> `KUBERNETES_RUNTIME` -> `minikube`.
- CLI runtime validation now uses the Go constants from `internal/domain/kubernetes.go`.
- Tests cover the empty CLI default and env-selected `k3s` Jenkins generation.

Validation:

- `go test ./internal/cli ./internal/generator ./internal/integration`
- `go test ./...`

<a id="stage-2-k3s-image-validation"></a>

### Stage 2: K3s image validation

Change:

- Add validation so `k3s`/`external` Docker build deployments require registry-qualified image names.
- Keep minikube behavior unchanged.

Status:

- Done.
- `GeneratePipeline` now validates image delivery before writing the Jenkinsfile.
- The validation is active only when deployment is enabled, runtime is `k3s`/`external`, and generated deploy commands will build a Docker image.
- Registry-qualified images are currently recognized when the first image path segment contains `.` or `:`, for example `registry.local/myapp`, `localhost:5000/myapp`, or `10.0.0.5:5000/myapp`.
- Minikube keeps the existing default image behavior.

Validation:

- focused generator tests
- `go test ./internal/generator`
- `go test ./...`

<a id="stage-3-required-tools-cleanup"></a>

### Stage 3: Required tools cleanup

Change:

- Add Docker to required tools only when generated commands require Docker, except minikube bootstrap.

Status:

- Done.
- For `k3s`/`external`, `docker` is now included in `RequiredTools` only when generated deploy commands will build/push an image.
- Minikube still requires `docker` for the current bootstrap path.
- Tests cover a `k3s` Helm chart without Dockerfile so it requires `kubectl` and `helm`, but not `docker`.

Validation:

- generator required-tools tests
- integration metadata preference tests
- `go test ./...`

<a id="stage-4-runtime-resolver-dedup"></a>

### Stage 4: Runtime resolver dedup

Change:

- Move shared runtime normalization to `internal/k8sruntime`.
- Remove local duplicated switch logic where practical.

Status:

- Done.
- Added `internal/k8sruntime.Resolve`, `IsSupported`, and `SupportedDescription`.
- CLI runtime validation now uses `internal/k8sruntime`.
- Generator runtime validation and env/default resolution now use `internal/k8sruntime`.
- Integration runtime env/default resolution now uses `internal/k8sruntime`.
- `domain` remains constants/DTO-only.

Validation:

- `internal/k8sruntime` tests
- `go test ./...`

<a id="recommended-first-batch"></a>

## Recommended First Batch

Start with Stage 1 only.

Reason:

- It fixes a real behavior bug with `KUBERNETES_RUNTIME`.
- It is small.
- It does not change generated Jenkins commands yet.
- It makes later stages easier to reason about.

<a id="follow-up-materials"></a>

## Follow-up Materials

Status:

- Added `K3S_IOT_SETUP.md` with the edge/IoT k3s workflow.
- Added `Jenkinsfile.k3s.example` as a separate k3s-oriented Jenkins pipeline example.
- The k3s example uses `--kubernetes-runtime k3s`, a registry-qualified `APP_IMAGE`, live `test-pipeline` checks, optional workload selector checks, and service-level realtime snapshots.
- The minikube example remains separate and unchanged in purpose.

<a id="review-follow-up-fixes"></a>

## Review Follow-up Fixes

Status:

- Done for the immediate review findings that did not require manifest image rewriting.
- `Jenkinsfile.k3s.example` now shell-quotes namespace, selector, smoke URL, and service values before appending them to shell commands.
- The k3s example no longer tries to interpolate `${namespace}` inside a Groovy triple-single-quoted string.
- `scripts/check-pipeline-on-project.sh` now rejects `--minikube-check` and `--start-minikube` when `--kubernetes-runtime` is `k3s` or `external`.
- `internal/k8sruntime.ResolveStrict` now rejects unsupported explicit or environment runtimes instead of silently falling back to minikube.
- CLI, generator, and integration flows now use strict runtime validation before running work.
- `K3S_IOT_SETUP.md` now warns that existing manifests must reference the same image passed through `--image`.
- `--image-injection workloads` now enables post-deploy image injection with `kubectl set image` for deployments, statefulsets, and daemonsets.
- `Jenkinsfile.k3s.example` and `K3S_IOT_SETUP.md` now show `--image-injection workloads` for k3s flows.

Remaining follow-up:

- Add more targeted image injection modes if needed, such as Helm values, Kustomize image transformer editing, or selector-scoped workload updates.
