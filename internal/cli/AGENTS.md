# CLI Context

`run.go` exposes `Run(args []string) int`, which is the testable entry point used by `main.go`.

## Responsibilities

- Parse commands: `analyze`, `generate`, `help`.
- Parse commands: `analyze`, `generate`, `test-pipeline`, `help`.
- Parse shared flags: `--platform`, `--output`, `--deploy`, `--deploy-strategy`, `--image`, `--verbose`, `--no-security`, `--no-tests`, `--check-tools`, `--run-kubernetes-checks`, `--keep-output`.
- Reorder flags so users can pass the project path before or after options.
- Validate that the project path exists and is a directory.
- Call analyzer/generator and print human-readable summaries.
- Call integration checks for generated Jenkins pipelines and return a non-zero exit code on failed checks.

## Change Guidance

- Do not call `os.Exit` from CLI helpers; return exit codes through `Run`.
- Keep `--platform` restricted to `jenkins`; other CI/CD targets are intentionally unsupported.
- Keep flag defaults aligned with `domain.Config` and generator expectations.
- Update `run_test.go` when changing argument parsing, default behavior, or generated output placement.
