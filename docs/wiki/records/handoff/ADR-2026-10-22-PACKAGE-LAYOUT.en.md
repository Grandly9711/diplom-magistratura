# ADR – Package boundaries and phased implementation

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-10-22-PACKAGE-LAYOUT.ru.md) · **English** · [简体中文](ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md)

</details>

<a id="adr--границы-пакетов-и-поэтапное-внедрение"></a>

Date: 22.10.2026. **adopted for phased implementation as directed by the owner**: “The amendments need to be adopted in the near future.” The basis is two architectural proposals on `45512a8` and [revisionism](../../../../handoff/ARCHIVE.en.md#review-implementation-reviewer-proposals-2026-10-22.md). Acceptance of requirements does not mean their implementation or independent acceptance. I01 – I31, K15–K24 and the previous ADR on trust, transport and GitOps are retained.

Directional dependencies, consumer-owned ports, clean domain, isolated infrastructure adapters and composition root of individual processes are accepted. The threat model is accepted in [revised](THREAT-MODEL-2026-10-22.en.md).

**Current structure and verifiable rules.**

| Area. | Purpose and permissible production dependencies |
|---|---|
| `internal/aprime/{attempt,effect,plan,target}` | Domain; stdlib without direct I/O and other domain packages |
| `internal/aprime/application` | Scripts, read projections, consumer-owned ports; domain and stdlib |
| `internal/aprime/application/uncertainty` | Applied scenario DispatchUncertain; moved from `internal/usecases/uncertainty` by a separate behavior-preserving slice of 23.10, awaits independent review |
| `internal/adapters/postgresql` | Existing SQL adapters; application/domain, database/sql and infrastructure |
| `internal/architecture` | Border check only; outside of frozen inventory `internal/aprime` |
| `conformance` | Test models, fixtures and integration wiring; can import real A′ adapters including nested modules |
| Legacy `internal/{cli,analyzer,generator,integration,domain,dora,k8sruntime,projectfs}` | Existing Jenkins CLI; no A′ imports |

Future `coordination`, `evidence`, `intake`, `operation` are created together with real rules and the first consumer. `StoreIdentity` and store projections don’t become domains just because of renaming the directory. `AttemptKey` remains an applied context. Transfer should not enhance validation under the guise of refactoring.

The new scenarios are located in `internal/aprime/application/<scenario>`; adapters in `internal/aprime/adapters/<backend>`; assembly in `cmd/aprime-*` and, if necessary, `internal/aprime/bootstrap`. Existing packages remain in place. Kubernetes/Argo/driver- types do not cross the application/domain boundary. Production domain/application does not import database/sql, net, os, syscall, unsafe, crypto/tls, crypto/ed25519 and external infrastructure. Import checks do not reveal all hidden side effects: the watches are transmitted explicitly, this additionally checks the review.

ARC-01: production domain/application uses explicit allowlist stdlib: `context`, `errors`, `fmt`, `math`, `regexp`, `slices`, `strings`, `time`. Any other dependency requires a separate extension of the verifiable policy. The resolution of a packet does not mean the permission of all its operations: for example, direct output via fmt and reading time.Now watches remain subject to code purity checks.

Adapters can use a common codec. `uncertaintyport → uncertaintywriter` is the permitted capacity bridge. Other adapter → adapter connections require explicit policy expansion along with the actual consumer. Grouping by process is allowed, but authority, LOGIN, and individual pools are determined by capability, not the name of the directory.

Test files and conformance fixtures can collect the integration path; they are verified separately from production restrictions. The ban on legacy/A mixing remains in place. Guard scans imports of all Go files in these areas, including build tags and nested modules. The Go build still checks import authorization and cycles. An unknown packet in scanned areas requires explicit classification. This is not a sandbox or runtime credentials isolation proof.

The cryptographic implementation is located behind the verification port/adapter. Typed SignatureCheck or `valid` from the database is not a permanent resolution: Controller and Executor PEP perform I31 checks for exact bytes, context, and actual fixed bundle. Replacing the algorithm requires separate checks of protocol, keys and compatibility.

**Accepted implementation procedure.**

| Step. | Outcome and completion criterion |
|---|---|
| Now. | Guard current graph, negative import control, SHA-pinned Actions, minimum permissions, race/govulncheck, CI baseline of the last two PG sets; current implementation status of a separate document |
| Before the next transfer | Divide the historical proof check into their revision and the current code check. Old packets/logs should not be rewrote; the new test should not require an update of the old hashes |
| Nearest Small Refactoring | Transfer uncertainty to application with the required imports/runners in one green slice; affected PG cases/controls should retain specific results and reasons for failures |
| First process | Composition root, strict configuration, shutdown, minimum capacity pools, ObservationWitness as a full vertical with challenge/read/sign/submit |
| First external I/O | TLS/cluster registration, separate Observe/MutateOwned credentials, RBAC and exact target; negative scenarios from the threat model |
| The following functional slices | Evidence domain, real cryptography and use-site verification, Executor/Controller, CRD/intake and Argo; new packets appear alongside behavior |
| Late navigation cleaning | Legacy stays in the same module by default; transferring to `internal/legacy` and `cmd/pipeline-tool` when needed. A separate module/repository is not required. |

Mass transfer of adapters/legacy is not a condition of the experiment. If such a transfer is made before the final fixation of digits, the affected profile shall be re-qualified. 2 – 3 days for everything is not accepted as a confirmed deadline.

Alias is type-compatible, but does not keep unexported methods available after a packet change. Transfers and mechanical edits of imports/runners are included in one collected commit or are accompanied by interoperability. SQL, formal and closed evidence are not edited in the refactoring commit. First, the current WIP of the packet owner is closed. Public entities are described by entity-comments; a glossary is introduced along with the respective domain entities.

**Addictions and acceptance.**

Zero externalities of the root module are AS-IS, not perpetual limitations. The pgx driver is already attached to the conformance modules. It is allowed to be added to runtime along with the first true composition root. client-go/controller-runtime is added with the Kubernetes adapter. Exact versions, go.sum, govulncheck and minimum import area are required. framework/DI is not required without a consumer. Tool-only govulncheck is installed separately, root go.mod does not change.

Each step is checked by the appropriate Go/PG tests and a read-only review of the second lead. SQL signature metadata does not count for Go crypto; synthetic driver faults for network COMMIT loss; fake API for Kubernetes e2e. The exact execution of the first step and the remaining gates are in [22.10 status](../../../../handoff/ARCHIVE.en.md#implementation-status-2026-10-22.md).

[Source document](../../../../handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md)
