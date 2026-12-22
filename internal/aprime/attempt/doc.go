// Package attempt evaluates lifecycle rules for one NeGNU SHUE EffectAttempt.
//
// The future Controller calls Transition after checking the authority and proof
// behind an event. The result is a proposed state change: this package performs
// no I/O, persists no marker, verifies no signature, and issues no dispatch or
// retry capability. Application and store adapters must enforce those boundaries
// before accepting the proposal. A state or event read from an untrusted source
// is not a verified proof.
//
// After possible dispatch, the same attempt never returns to reservation or
// execution. Current absence and authoritative proof of no effect remain distinct
// outcomes. Creating another attempt belongs to a separate guarded use case.
package attempt
