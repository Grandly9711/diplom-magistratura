# Internal Package Context

The `internal` tree holds the Go implementation of `pipeline-tool`.

It also contains the A′ prototype. Follow
`../handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md` for the accepted dependency rules
and `../handoff/IMPLEMENTATION-STATUS-2026-10-22.md` for current capabilities.
`aprime` is domain/application, `adapters/postgresql` is infrastructure,
`aprime/application/uncertainty` records the first dispatched attempt's unknown
outcome through consumer-owned ports. `architecture` checks imports with the root Go suite. The package
roles below describe legacy; legacy and A′ must not import each other.

## Package Roles

- `cli`: command parsing, flag defaults, path validation, console output.
- `analyzer`: filesystem inspection and project metadata detection.
- `generator`: pipeline rendering and writing output files.
- `integration`: end-to-end checks for generated Jenkins pipeline files and optional Kubernetes readiness.
- `domain`: shared data structs only.

## Change Guidance

- Avoid dependency cycles; `cli`, `analyzer`, and `generator` may use `domain`, but `domain` should stay dependency-free.
- Keep filesystem side effects concentrated: analyzer reads project files, generator writes pipeline files, CLI validates user input.
- Add tests near the package whose behavior changes.
- Keep helper names concrete because analyzer and generator contain similar automation-target helpers.
