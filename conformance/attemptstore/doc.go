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
// The included test-only mutex model validates the suite, not PostgreSQL
// isolation, durability, credentials, a trusted clock, proof verification or
// Kubernetes fencing. A real adapter needs an explicit disposable database,
// an Effect rehydration/event-seed contract and an accepted schema/clock
// contract; no database version or durable Operation FSM is selected here.
package attemptstore
