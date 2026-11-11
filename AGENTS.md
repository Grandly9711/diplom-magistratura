# A′ Project Context

This checkout contains the A′ command-line components, PostgreSQL migrations,
conformance suites and revision-pinned evidence. Start with [README.md](README.md)
for current entry points. Read [the package layout ADR](handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md),
[the threat model](handoff/THREAT-MODEL-2026-10-22.md) and the relevant handoff before
changing an authority boundary. Find original reports and older test instructions in the [Git catalogue](handoff/ARCHIVE.md).

Shared skills live in `.agents/skills/`. Use `implement-a-prime` for an implementation
slice and follow its entity-comment guidance for public types and entry points.
Distinguish implemented and observed properties from TARGET requirements.

## Code and validation

- `cmd/aprime-*` contains the command entry points. Keep role credentials and
  signed profiles explicit at the composition boundary.
- `internal/aprime` contains domain, application, adapters and bootstrap code.
  `internal/architecture` tests import boundaries, including nested Go modules.
- `sql/operationstore` keeps the migration chain. Preserve source versions
  and signed byte profiles consumed by existing applications.
- Build the commands with `go build -buildvcs=false -mod=readonly -o tmp/bin/ ./cmd/...`.
- Use `python3 -I -B scripts/check-aprime.py --output <new-directory>` for the
  source gate and pinned historical verification. The `--live-postgres` option
  runs the five owned disposable PostgreSQL baselines.
- Preserve historical evidence bytes and use each packet's recorded Git
  revision for reproduction. Report new tests and limitations separately.
- Use the isolated Jenkins build profile and the independently scoped observer
  defined under `k8s/`. Use the owned conformance stands for live tests.
