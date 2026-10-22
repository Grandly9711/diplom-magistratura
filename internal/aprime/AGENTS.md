# A′ package context

Apply `../../handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md` and the existing trust,
GitOps and attestation ADRs. Domain and application do not import infrastructure
or perform direct I/O; consumers own their ports. Time and credentials are
explicit inputs/capabilities, not ambient process state.

New application scenarios belong under `application/<scenario>`. Add a domain
context only with real rules and a consumer. Read projections and worker authority
context do not become domain entities merely by moving their declarations.
Kubernetes/driver types stay behind adapters. Signature-check DTOs and database
`valid` records never replace current cryptographic checks at the point of use.

Keep comments explicit about purpose, caller/lifecycle, authority and failure.
Original historical auditors enumerate Go sources recursively under this directory.
The current gate in `../../scripts/check-aprime.py` runs historical checks on
their pinned Git tree and fresh checks on current sources. Do not rewrite old
evidence or relocate another owner's WIP. The architecture guard itself is in
`../architecture` and runs with `go test ./...`.
