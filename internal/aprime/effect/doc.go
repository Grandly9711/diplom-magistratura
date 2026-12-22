// Package effect keeps the local history of one NeGNU SHUE Effect and its attempts.
//
// A future application service constructs an Effect with opaque references to
// its Operation and immutable Plan, then proposes attempts and transitions using
// already verified facts. The aggregate uses package attempt for lifecycle rules
// and checks reference binding, local retry eligibility, and dispatch metadata.
// It performs no I/O and supplies no authorization or dispatch capability.
//
// Basis references do not prove signatures, trust, freshness, record existence,
// or protocol-specific NO_EFFECT. The application must check those independently
// and persist a returned value with its expected previous version before I/O.
// It must also check that the Operation still permits work; a locally retryable
// cancelled attempt cannot reopen a rejected or completed Operation. Record
// references are scoped by kind, so changing the kind requires independent
// resolution and verification of that record, not just another metadata label.
// Concurrent value snapshots can diverge; only an external transactional store
// with CAS, scope/epoch checks, and atomic reservations can select one writer.
//
// Replay reconstructs an Effect from exact ordered BeginAttempt/Advance entries
// through these same rules, checking the recorded and committed versions. A
// snapshot does not determine basis-free event history. Replay checks structure;
// authoritative storage and independently verified Basis records remain required.
package effect
