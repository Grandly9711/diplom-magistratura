# Shared Project-FS Helpers Refactor Context

<details>
<summary>In other languages</summary>

[Русский](projectfs-refactor-context.ru.md) · **English** · [简体中文](projectfs-refactor-context.zh-CN.md)

</details>

<a id="shared-project-fs-helpers-refactor-context"></a>

This file captures the plan to remove duplicated read-only project-inspection helpers that currently live in both `internal/analyzer` and `internal/generator`.

This corresponds to "Point 1" of the latest code analysis: extract the shared filesystem/automation-detection helpers into one internal leaf package.

No source-code changes should be made from this plan without explicit user approval for a specific batch. This file is the plan only.

<a id="goal"></a>

## Goal

- Have one home for read-only helpers that probe a project directory.
- Keep `analyzer` and `generator` behavior byte-for-byte identical.
- Avoid future drift between the two copies.

<a id="hard-constraints-from-agentsmd--do-not-violate"></a>

## Hard Constraints (from AGENTS.md — do not violate)

- `internal/domain/AGENTS.md`: domain must stay **free of behavior and dependency-free**. The shared helpers MUST NOT go into `internal/domain`.
- `internal/AGENTS.md`: "Avoid dependency cycles." The new package must be a **leaf** package: it may import only the standard library, never `analyzer`, `generator`, `cli`, or `integration`. Follow the existing `internal/k8sruntime` precedent (a small shared leaf package, constants stay in `domain`).
- `internal/AGENTS.md`: "Keep helper names concrete because analyzer and generator contain similar automation-target helpers." → The duplication is known to maintainers. Keep exported names concrete (e.g. `HasMakeTarget`, `DetectAutomationTool`), do not collapse them into vague generic names.
- `internal/generator/AGENTS.md`: "Keep generated output deterministic; tests often assert string fragments." → The generated Jenkinsfile must not change.
- `internal/analyzer/AGENTS.md`: "Treat missing or malformed files as 'not detected'; analyzer should not fail hard." → Preserve the error-swallowing behavior (helpers return false/empty on read/parse errors, never panic/error).

<a id="verified-inventory-byte-compared-between-analyzergo-and-generatorgo"></a>

## Verified Inventory (byte-compared between analyzer.go and generator.go)

IDENTICAL in both files — safe mechanical move:

- `pathExists(projectPath, name string) bool`
- `hasNamedTarget(path, target string) bool`
- `hasMakeTarget(projectPath, target string) bool`
- `hasTaskfileTask(projectPath, target string) bool`
- `hasJustTarget(projectPath, target string) bool`
- `hasPackageScript(projectPath, script string) bool`
- `detectAutomationTool(projectPath, target string) string`
- `hasKustomize(projectPath string) bool`

DIVERGENT — same effective behavior, different implementation. Needs a deliberate choice of which implementation survives (see below). Do NOT assume they are identical:

- `getPackageScripts(projectPath string) map[string]string`
- `hasHelmChart(projectPath string) bool`

<a id="divergence-details-the-easy-to-break-part"></a>

## Divergence Details (the easy-to-break part)

<a id="getpackagescripts"></a>

### `getPackageScripts`

- analyzer version: reads through analyzer-only `readPackageJSON()` which returns `interface{}`, then type-asserts.
- generator version: self-contained — `os.ReadFile(package.json)` + `json.Unmarshal` directly.
- Both return a map of script-name → non-empty command string.
- Decision: the shared package should use the **self-contained generator implementation** (no dependency on analyzer's `readPackageJSON`).
- Note: `readPackageJSON` stays in `analyzer` — it is also used for language detection (analyzer.go:34) and `hasJavaScriptWorkspaces` (analyzer.go:423), so it does not move.

<a id="hashelmchart"></a>

### `hasHelmChart`

- analyzer version: probes `Chart.yaml`, `chart/Chart.yaml`, `helm/Chart.yaml`, then `globExists(projectPath, "charts/*/Chart.yaml")`.
- generator version: probes `Chart.yaml`, `helm/Chart.yaml`, `chart/Chart.yaml`, then `filepath.Glob(.../charts/*/Chart.yaml)`.
- Same effective set of locations; only probe order and glob helper differ.
- Decision: shared version should call `filepath.Glob` directly (self-contained), matching the generator implementation, because `globExists` is analyzer-only.
- Note: `globExists` stays in `analyzer` — it is used for C/C#/Java detection (analyzer.go:183,187,590) and is not needed by generator.

<a id="functions-that-must-not-move-stay-package-local"></a>

## Functions That Must NOT Move (stay package-local)

- analyzer-only: `globExists`, `readPackageJSON`, `hasJavaScriptWorkspaces`, `hasMultipleServiceDirectories`, `hasAutomationTarget`, the `read*` manifest readers, and the `detect*Framework` helpers.
- generator-only: `getAutomationCommand` (wraps `detectAutomationTool` and maps a tool to its concrete run command — generator concern, keep it in generator).

<a id="call-sites-to-update-every-reference-must-switch-to-the-new-package"></a>

## Call Sites To Update (every reference must switch to the new package)

Consumers are ONLY `analyzer` and `generator` (confirmed: `cli` and `integration` do not use any of these helpers).

- `pathExists`: analyzer ~22 call sites, generator ~13 call sites.
- `hasNamedTarget`: analyzer 3, generator 3 (called via the make/task/just helpers).
- `hasMakeTarget`: analyzer 1, generator 2.
- `hasTaskfileTask`: analyzer 1, generator 1.
- `hasJustTarget`: analyzer 1, generator 1.
- `hasPackageScript`: analyzer 2, generator 2.
- `detectAutomationTool`: analyzer 1 (`hasAutomationTarget`), generator 1 (`getAutomationCommand`).
- `getPackageScripts`: analyzer 1 (`hasPackageScript`), generator 1.
- `hasHelmChart`: analyzer 1 (`detectDeployment`), generator 1 (`validateExplicitDeploymentStrategy`).
- `hasKustomize`: analyzer 1 (`detectDeployment`), generator 1 (`validateExplicitDeploymentStrategy`).

<a id="package-decided"></a>

## Package (decided)

- Name: `internal/projectfs` (read-only project filesystem/automation probes). Chosen as the safest option: it follows the Go `fs`-suffix convention (cf. `io/fs`, `testing/fstest`), scopes accurately to read-only inspection, and keeps this doc + its filename internally consistent (no rename risk). Rejected alternatives: `projectscan` (implies active directory walking, which most of these helpers do not do) and `detectfs` (implies detection logic, which stays in `analyzer`).
- Exports (concrete names, per AGENTS.md guidance): `PathExists`, `HasNamedTarget`, `HasMakeTarget`, `HasTaskfileTask`, `HasJustTarget`, `HasPackageScript`, `DetectAutomationTool`, `GetPackageScripts`, `HasHelmChart`, `HasKustomize`.
- Imports: standard library only.

<a id="staged-plan"></a>

## Staged Plan

<a id="stage-1-move-the-dependency-free-identical-helpers-mechanical-lowest-risk"></a>

### Stage 1: Move the dependency-free identical helpers (mechanical, lowest risk)

Scope correction (found during execution): of the 8 byte-identical helpers, two (`hasPackageScript`, `detectAutomationTool`) transitively depend on the DIVERGENT `getPackageScripts` (Stage 2), so they cannot move cleanly yet. Stage 1 therefore moves the 6 helpers that are both identical AND free of any Stage-2 dependency: `PathExists`, `HasNamedTarget`, `HasMakeTarget`, `HasTaskfileTask`, `HasJustTarget`, `HasKustomize`.

- Create `internal/projectfs` with the 6 helpers, exported.
- Replace the analyzer + generator copies with calls to `projectfs.*`.
- Delete the now-unused local copies.
- Add `internal/projectfs/projectfs_test.go` covering each helper with temp dirs.

Status: Done.

- `internal/projectfs/projectfs.go` created with the 6 exported helpers (stdlib-only leaf package) plus `projectfs_test.go`.
- `analyzer.go` and `generator.go` now call `projectfs.*` (29 and 17 sites) and their local copies of the 6 helpers were deleted.
- Net change: 48 insertions / 190 deletions across the two files.
- Validation green: `go build ./...`, `go vet ./...`, `go test ./...`, `gofmt -l .`. Generator string-fragment tests still pass (output unchanged).

<a id="stage-2-reconcile-the-divergent--dependent-helpers-deliberate"></a>

### Stage 2: Reconcile the divergent + dependent helpers (deliberate)

- Move `GetPackageScripts` using the self-contained file-read implementation (the generator variant; analyzer's `readPackageJSON` route is dropped here).
- Move `HasHelmChart` using the direct `filepath.Glob` implementation.
- Move `HasPackageScript` and `DetectAutomationTool` (deferred from Stage 1 because they depend on `getPackageScripts`).
- Update analyzer + generator call sites; delete local copies.
- Keep `readPackageJSON` and `globExists` in analyzer.

Status: Done.

- `internal/projectfs` now exports all 10 helpers; `GetPackageScripts` uses the self-contained `os.ReadFile` + `json.Unmarshal` variant, `HasHelmChart` uses the direct `filepath.Glob` variant.
- analyzer and generator local copies of `getPackageScripts`, `hasPackageScript`, `detectAutomationTool`, and `hasHelmChart` were deleted; call sites now use `projectfs.*`. `hasAutomationTarget` stays in analyzer; `getAutomationCommand` stays in generator; both call `projectfs.DetectAutomationTool`.
- The now-unused `encoding/json` import was removed from `generator.go`.
- `readPackageJSON` and `globExists` remain analyzer-local as planned.
- Tests for the 4 added helpers were appended to `projectfs_test.go`.
- Validation green: `go build ./...`, `go vet ./...`, `go test ./...`, `gofmt -l .`. Combined Stage 1+2 reduction: 46 insertions / 309 deletions across analyzer.go + generator.go.

<a id="refactor-complete"></a>

## Refactor Complete

Both stages are done. All duplicated read-only project-inspection helpers now live in the `internal/projectfs` leaf package with their own tests, and the analyzer/generator duplication this plan targeted is eliminated.

<a id="validation-must-stay-green-at-every-stage"></a>

## Validation (must stay green at every stage)

- `go build ./...`
- `go vet ./...`
- `go test ./...`  (currently all packages pass)
- `gofmt -l .`     (currently clean)
- Spot-check `git diff` of generated Jenkinsfile-related tests: the generator output assertions must be unchanged (no behavior drift).

<a id="baseline-captured-before-any-change"></a>

## Baseline (captured before any change)

- Go toolchain: go1.26.0; `go.mod` declares `go 1.25.0` (valid, leave as is).
- `go build`, `go vet`, `go test ./...`, `gofmt -l .` all clean as of this plan.
- Non-test LOC ~4801, test LOC ~2746.

<a id="out-of-scope-for-this-refactor"></a>

## Out Of Scope For This Refactor

- The dead-code cleanup (`firstDeploymentName`, `appendShellCommands`, the unreachable `case "deploy"` in `getJenkinsScript`) — separate batch.
- The `hasReadyCondition` anonymous-struct-parameter cleanup — separate batch.
- The redundant `time.RFC3339`-duplicate layout in `dora.go` — separate batch.

<a id="approval-rule"></a>

## Approval Rule

No code changes should be made from this context until the user approves a specific stage. Start with Stage 1 only.
