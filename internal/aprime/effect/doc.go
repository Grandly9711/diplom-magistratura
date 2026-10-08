// Package effect keeps the local history of one A′ Effect and its attempts.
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
// Concurrent value snapshots can diverge; only an external transactional store
// with CAS, scope/epoch checks, and atomic reservations can select one writer.
package effect
