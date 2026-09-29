# Internal Package Context

The `internal` tree holds the Go implementation of `pipeline-tool`.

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
