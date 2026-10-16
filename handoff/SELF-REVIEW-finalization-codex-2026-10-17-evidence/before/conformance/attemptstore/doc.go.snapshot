// Package attemptstore provides reusable tests for an application AttemptStore
// adapter. Adapter tests explicitly call Run with an isolated fixture factory;
// importing this package starts no database, initializes no schema and does no I/O.
//
// The suite sends CommitAttempt directly, without the service's preliminary
// eligibility check. It requires the store to arbitrate versions and current
// Operation/scope/claim/accepted-context gates, store-wide AttemptID uniqueness
// and preserve Plan and attempt history. Known rejection must not write; loss of
// the commit response can still be ambiguous and needs adapter-specific faults.
// RunCommitRecovery tests proposal ambiguity; RunQueryRecovery inspects the
// stored outcome and closed/uncertain history through a reopened runtime client
// and read-only query, without hidden repeat calls or new proposals.
// Lease expiry alone retains reads under the current exact key. These reads
// cannot renew a claim or admit a commit; a new live claim rejects the old key.
// Factories receive Seed with exact ordered BeginAttempt/Advance entries, not an
// Effect snapshot. Loads replay authoritative entries with committed versions;
// InspectJournal independently checks original inputs/order and append-only
// preservation after commits, known rejection and recovery reads.
// A privileged SetJournal fault leaves the retryable projection/version intact
// while truncating history: runtime load must fail with a zero snapshot and
// commit must refuse without writing. Restoring history permits both again.
// A valid replacement journal of the same length/version must supply all Effect
// facts on a successful load, or produce a zero-result error. Validation alone
// cannot justify returning retryable projection facts or committing through them.
// The included test-only mutex model validates the suite, not PostgreSQL
// isolation, durability, credentials, a trusted clock, proof verification or
// Kubernetes fencing. A real adapter needs an explicit disposable database,
// an accepted schema/clock contract and durable event storage; no database
// version, trusted clock algorithm or durable Operation FSM is selected here.
package attemptstore
