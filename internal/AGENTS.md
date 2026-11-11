# Internal Package Context

Follow the dependency boundaries in
[the package layout ADR](../handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md).
`aprime` contains the domain, application services, runtime adapters and
composition code. Application services own their ports. The PostgreSQL
adapters in `adapters/postgresql` implement narrow store contracts.
`architecture` tests import boundaries in the Go suite.

Keep time and external I/O behind explicit capabilities. Use existing domain
types and preserve the behavior of the normal command entry points. Consult
the nearest `AGENTS.md` and the current slice handoff for each authority boundary.
