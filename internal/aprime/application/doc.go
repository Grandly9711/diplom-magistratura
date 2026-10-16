// Package application coordinates proposal and read-only inspection of an
// EffectAttempt using consumer-owned store ports. Only an active logical
// Operation may propose new work; a cancelled attempt cannot reopen a closed or
// superseded Operation. Reads validate exact context while allowing inspection
// of closed work and an expired but still current claim. Reading never renews a
// lease; a missing ID is not proof of absence of an external effect.
//
// The store supplies authoritative detached snapshots and commits by checking
// Operation/Effect versions and current scope/worker/epoch in one transaction.
// This package provides no store adapter, credentials, lease clock, intent
// admission, CR lifecycle, proof verifier, Guard, budget reservation or dispatch.
// Its read projections are not a persistent Operation FSM. Successful proposal
// leaves the attempt Proposed, without an AuthorizedCommand or I/O permission.
// WitnessFinalizationQueryService separately inspects immutable completion
// commands and full journals. It checks structural proof/check/transition
// bindings, not signatures, and grants no write, release or dispatch authority.
// Authentication, claim/lease rules and atomic storage remain adapter contracts.
// Separate gate_ports.go interfaces specify future dispatch/change adapters;
// no composition root or runtime dispatch/change implementation consumes them.
package application
