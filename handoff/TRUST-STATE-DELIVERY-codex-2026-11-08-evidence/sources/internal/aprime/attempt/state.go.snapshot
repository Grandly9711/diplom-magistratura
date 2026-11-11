package attempt

import (
	"errors"
	"fmt"
)

// State names one step of the accepted EffectAttempt lifecycle. Transition checks
// this vocabulary; merely constructing a State does not validate persisted data
// or establish the evidence needed to authorize an effect.
type State string

const (
	// Proposed awaits a Guard decision for a new attempt.
	Proposed State = "proposed"
	// Reserved awaits dispatch after Guard approval and budget reservation.
	Reserved State = "reserved"
	// Executing records possible dispatch; it does not prove that I/O occurred.
	Executing State = "executing"
	// Verifying awaits independent verification after a response.
	Verifying State = "verifying"
	// Indeterminate preserves uncertainty after possible dispatch.
	Indeterminate State = "indeterminate"
	// Reconciling classifies accepted observations or protocol proofs.
	Reconciling State = "reconciling"
	// Succeeded is terminal after an accepted observation of the intended effect.
	Succeeded State = "succeeded"
	// FailedNoEffect is terminal after authoritative proof of no effect.
	FailedNoEffect State = "failed_no_effect"
	// ReconciledAbsent is terminal current absence with historical outcome unknown.
	ReconciledAbsent State = "reconciled_absent"
	// Denied is terminal Guard refusal before reservation.
	Denied State = "denied"
	// NoOp is terminal when Guard determines that no dispatch is needed.
	NoOp State = "noop"
	// Cancelled is terminal cancellation before possible dispatch.
	Cancelled State = "cancelled"
	// AttentionRequired is terminal escalation without a claim of no effect.
	AttentionRequired State = "attention_required"
)

// Event is a lifecycle fact supplied by a trusted application caller, rather
// than a raw HTTP status or an Advisor command. Proof-bearing events require
// separate verification of attempt, target, freshness, and current trust before
// use; this package deliberately does not implement that verification.
type Event string

const (
	// GuardAllow asserts a fresh approval and successful budget reservation.
	GuardAllow Event = "guard_allow"
	// GuardDeny asserts a Guard refusal before reservation.
	GuardDeny Event = "guard_deny"
	// GuardNoOp asserts a Guard decision requiring no dispatch.
	GuardNoOp Event = "guard_noop"
	// CancelBeforeDispatch asserts a verified cancellation before a dispatch marker.
	// Both source states require coordinator/platform authority. Proposed also
	// requires no reservation/use; Reserved cancels only with its source-bound reason;
	// reason, epoch, Guard precedence and authority are checked at the store API.
	CancelBeforeDispatch Event = "cancel_before_dispatch"
	// DispatchCommitted asserts durable marker/reservation and dispatch gates.
	// Transition itself commits nothing and grants no permission to perform I/O.
	DispatchCommitted Event = "dispatch_committed"
	// ResponseReceived records an API response without asserting verified success.
	ResponseReceived Event = "response_received"
	// NoEffectProven asserts an accepted, operation-specific proof of no effect.
	// A timeout, current NotFound, or Executor assertion alone is insufficient.
	NoEffectProven Event = "no_effect_proven"
	// DispatchUncertain preserves an ambiguous outcome after the dispatch marker.
	DispatchUncertain Event = "dispatch_uncertain"
	// EffectObserved asserts accepted independent evidence of the intended effect.
	EffectObserved Event = "effect_observed"
	// CurrentAbsenceObserved asserts current absence, not historical no-effect.
	CurrentAbsenceObserved Event = "current_absence_observed"
	// EvidenceUnavailable returns verification to uncertainty on stale/missing evidence.
	EvidenceUnavailable Event = "evidence_unavailable"
	// ReconciliationStarted begins Controller reconciliation from uncertainty.
	ReconciliationStarted Event = "reconciliation_started"
	// ObserveOrWait leaves an uncertain attempt unchanged without dispatch.
	ObserveOrWait Event = "observe_or_wait"
	// StillUnknown records reconciliation that could not establish an outcome.
	StillUnknown Event = "still_unknown"
	// EscalateReconciliation records a Controller decision requiring attention.
	EscalateReconciliation Event = "escalate_reconciliation"
)

// ErrInvalidTransition identifies unknown inputs and forbidden lifecycle changes.
// Transition wraps it with the rejected state and event and preserves the state.
var ErrInvalidTransition = errors.New("invalid effect attempt transition")

// Terminal reports whether the attempt's outcome is final in the local FSM.
// It does not authorize another attempt, release a placement hold, create a
// binding, or substitute for an outcome attestation. Unknown states return false.
func (s State) Terminal() bool {
	switch s {
	case Succeeded, FailedNoEffect, ReconciledAbsent, Denied, NoOp, Cancelled, AttentionRequired:
		return true
	default:
		return false
	}
}

// Transition proposes the next state for a verified lifecycle event. The caller
// must serialize and persist an accepted proposal and its proof separately.
// Unknown inputs and forbidden transitions return the original state and an
// ErrInvalidTransition; terminal outcomes cannot be reopened or overwritten.
func Transition(state State, event Event) (State, error) {
	switch state {
	case Proposed:
		switch event {
		case CancelBeforeDispatch:
			return Cancelled, nil
		case GuardAllow:
			return Reserved, nil
		case GuardDeny:
			return Denied, nil
		case GuardNoOp:
			return NoOp, nil
		}
	case Reserved:
		switch event {
		case CancelBeforeDispatch:
			return Cancelled, nil
		case DispatchCommitted:
			return Executing, nil
		}
	case Executing:
		switch event {
		case ResponseReceived:
			return Verifying, nil
		case NoEffectProven:
			return FailedNoEffect, nil
		case DispatchUncertain:
			return Indeterminate, nil
		}
	case Verifying:
		switch event {
		case EffectObserved:
			return Succeeded, nil
		case NoEffectProven:
			return FailedNoEffect, nil
		case CurrentAbsenceObserved:
			return ReconciledAbsent, nil
		case EvidenceUnavailable:
			return Indeterminate, nil
		}
	case Indeterminate:
		switch event {
		case ReconciliationStarted:
			return Reconciling, nil
		case ObserveOrWait:
			return Indeterminate, nil
		}
	case Reconciling:
		switch event {
		case EffectObserved:
			return Succeeded, nil
		case NoEffectProven:
			return FailedNoEffect, nil
		case CurrentAbsenceObserved:
			return ReconciledAbsent, nil
		case StillUnknown:
			return Indeterminate, nil
		case EscalateReconciliation:
			return AttentionRequired, nil
		}
	}
	return state, fmt.Errorf("%w: state=%q event=%q", ErrInvalidTransition, state, event)
}
