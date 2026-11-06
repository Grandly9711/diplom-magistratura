# Project Context

## Current handoff and agent roles (29 September 2026)

This tree is the surviving **legacy Jenkins CLI** with an incomplete M0.2 context-isolation change. It is not the trusted A′ implementation. Read `handoff/START-HERE.md` before adding A′ behavior; distinguish implemented, tested, and target properties. The former PostgreSQL v1 and the pre-archive Git history are lost; a new Git root exists (`65469e4 first commit`, 29 September 2026). On 30 September 2026 this tree passed `go build ./...`, `go vet ./...`, `go test ./...`, `gofmt -l .` and the fake-`kubectl` shell tests: it is a green **legacy** baseline, not evidence of A′ properties.

Shared project skills live in `.agents/skills/`: `implement-a-prime` for Codex and Astra, `review-a-prime` for their independent read-only reviews, and `prepare-a-prime-routine` for Copilot assignments. Codex and Astra own separate slices and propose fixes to each other without editing the reviewed slice. Copilot handles only bounded routine work, and a lead reviews its full diff. Each new public entity and important entry point should describe its purpose, lifecycle/caller, authority and failure behavior as specified in `.agents/skills/implement-a-prime/references/entity-comments.md`.

This repository contains a Go CLI named `pipeline-tool`. It analyzes an arbitrary project directory and generates a Jenkins CI/CD pipeline. The repo also includes Docker, Kubernetes, Jenkins, and minikube assets for local demos and validation.

## Accepted follow-up (22 October 2026)

The owner requested near-term adoption of Claude's architecture and threat-model
proposals. Apply the corrected staged decision in
`handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md` and the corresponding
`handoff/THREAT-MODEL-2026-10-22.md`. Current AS-IS and tested boundaries are in
`handoff/IMPLEMENTATION-STATUS-2026-10-22.md`. Requirements marked TARGET remain unimplemented.
The import guard lives in `internal/architecture` to avoid extending frozen
`internal/aprime` evidence inventories. Preserve historical packets; do not update
their hashes to turn a refactor into historical acceptance.
Run `python3 -I -B scripts/check-aprime.py --output <new-directory>` for the
current source gate plus revision-pinned historical protocol checks. Add
`--live-postgres` for all five owned disposable PG baselines. Historical local
WIP/config preservation claims remain explicitly unreproduced; see
`handoff/HANDOFF-codex-historical-evidence-2026-10-22.md` for the exact scope.

## Top-Level Map

- `main.go` is intentionally thin and delegates to `internal/cli.Run`.
- `internal/domain` contains shared DTOs used across the analyzer and generator.
- `internal/analyzer` detects project language, framework, structure, testing, build tools, and deployment hints.
- `internal/generator` converts detected project info plus config into pipeline files.
- `internal/integration` runs program-level integration checks for generated Jenkins pipelines.
- `internal/cli` parses commands and flags, validates input paths, and prints summaries.
- `scripts` contains Bash helpers for generated-pipeline validation and live minikube service checks.
- `k8s` contains manifests for running the tool as a Kubernetes Job and for running Jenkins in minikube.

## Commands

- Run tests: `go test ./...`
- Build locally: `go build -o pipeline-tool .`
- Analyze a project: `go run . analyze <project-path>`
- Generate a Jenkins pipeline: `go run . generate <project-path> --deploy --image myapp`
- Integration-test a Jenkins pipeline: `go run . test-pipeline <project-path> --deploy --check-tools`

## Conventions

- Keep CLI behavior small and explicit; business logic belongs in `internal/analyzer` or `internal/generator`.
- When adding a new detected ecosystem, update analyzer detection, Jenkins generator commands, and tests together.
- When changing generated pipeline output, add or update focused tests in `internal/generator`.
- Generated files are written to the analyzed project by default unless `--output` is provided.
- User-facing CLI text is intended for Russian output; verify file encoding before editing those strings.

## Validation Notes

- Prefer `go test ./...` after Go changes.
- Bash scripts assume Linux-like tooling, `kubectl`, and optionally `minikube`/`docker`; do not rely on them in unit tests.
- Kubernetes manifests are demo/local-development oriented, not hardened production defaults.
