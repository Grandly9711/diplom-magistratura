package effect

import (
	"errors"
	"fmt"
	"math"
	"strings"

	"pipeline-tool/internal/aprime/attempt"
)

// Identity binds one external effect to its accepted operation and immutable plan. [New]
// checks that all three references are present. The store is responsible for their
// uniqueness and for preserving the plan content to which PlanID refers.
type Identity struct {
	// OperationID identifies the accepted change request whose effect this aggregate
	// tracks. Multiple lifecycle decisions can refer back to this same operation.
	OperationID string
	// EffectID is the stable identity of the external change across its permitted
	// attempts. Each physical attempt receives its own identifier.
	EffectID string
	// PlanID fixes the immutable plan on which the effect's attempts are based. A
	// matching identifier still requires the application to resolve and verify the
	// plan.
	PlanID string
}

// Valid reports whether all three references are present and have no surrounding whitespace.
func (i Identity) Valid() bool {
	return reference(i.OperationID) && reference(i.EffectID) && reference(i.PlanID)
}

// Binding identifies the exact attempt described by a Basis record. Advance
// compares every field to the aggregate; it does not verify the record's content.
type Binding struct {
	Identity
	AttemptID string
}

// BasisKind distinguishes records used by the application to justify an event.
// Correct kind and binding are metadata checks, not evidence verification.
type BasisKind string

const (
	// GuardDecisionRecord refers to a decision for this exact attempt and plan.
	GuardDecisionRecord BasisKind = "guard_decision"
	// CancellationRecord refers to cancellation before a dispatch marker.
	CancellationRecord BasisKind = "cancellation"
	// AuthorizedCommandRecord refers to the command checked by the dispatch gates.
	AuthorizedCommandRecord BasisKind = "authorized_command"
	// ReceiptRecord refers to a response; it cannot justify success by itself.
	ReceiptRecord BasisKind = "receipt"
	// NoEffectProofRecord refers to accepted, operation-specific proof of no effect.
	NoEffectProofRecord BasisKind = "no_effect_proof"
	// WitnessEffectRecord refers to verified evidence of the intended effect.
	WitnessEffectRecord BasisKind = "witness_effect"
	// WitnessAbsenceRecord refers to current absence, not historical no-effect.
	WitnessAbsenceRecord BasisKind = "witness_absence"
	// EscalationRecord refers to deterministic Controller escalation.
	EscalationRecord BasisKind = "escalation"
)

// Basis is a typed reference to an immutable record for one exact attempt. Its
// caller must check authority, proof semantics, and current trust before Advance.
// Changing Binding cannot turn an old record into a fresh verified proof.
// References are local to Kind: cross-kind relabeling is not detected here.
// The application must resolve Kind/Reference to the correct immutable record.
type Basis struct {
	Kind      BasisKind
	Reference string
	Binding   Binding
}

// Input carries a lifecycle fact and the record supporting it. GuardAllow alone
// additionally requires a new ReservationRef. This reference must be checked and
// committed with the Guard decision by the future store; no budget is spent here.
type Input struct {
	Event          attempt.Event
	Basis          Basis
	ReservationRef string
}

// DispatchStatus is monotonic metadata for a single physical attempt. The marker
// over-approximates sending; neither it nor a response proves the intended effect.
type DispatchStatus string

const (
	// NotCommitted means no dispatch marker has been proposed for this attempt.
	NotCommitted DispatchStatus = "not_committed"
	// MayHaveBeenSent means the marker must be committed before any dispatch I/O.
	MayHaveBeenSent DispatchStatus = "may_have_been_sent"
	// ResponseReceived records a receipt and retains possible historical dispatch.
	ResponseReceived DispatchStatus = "response_received"
)

// AttemptSnapshot is a detached view of one attempt's state and supporting
// references. Editing a returned view cannot alter the aggregate. Proof-bearing
// fields remain assertions about records until independently verified.
type AttemptSnapshot struct {
	ID string
	// Number is the attempt's position in this effect's history. Version tracks
	// changes within the attempt and is distinct from the aggregate version.
	Number  int
	Version int64
	State   attempt.State
	// Dispatch records whether a request may already have been sent. Reconstructing
	// an attempt from a receipt alone cannot establish that a retry is safe.
	Dispatch DispatchStatus
	Guard    Basis
	// ReservationRef identifies the reservation retained for the attempt. The
	// reference lets the caller locate the record whose validity it must check.
	ReservationRef string
	Command        Basis
	Receipt        Basis
	// Outcome identifies the record used to justify the terminal classification. Its
	// kind and binding must agree with the transition and this exact attempt.
	Outcome Basis
}

// Effect is the local history of one intended external change and its attempts.
// [Effect.BeginAttempt] and [Effect.Advance] return updated values while preserving the
// caller's previous snapshot. The application presents the expected previous version when
// persisting the proposal. [Replay] rebuilds the aggregate from ordered entries using the
// same lifecycle checks.
type Effect struct {
	identity Identity
	version  int64
	attempts []AttemptSnapshot
}

var (
	// ErrReference rejects empty or untrimmed identity, attempt, or reservation IDs.
	ErrReference = errors.New("effect: invalid reference")
	// ErrRetry rejects a new attempt without an eligible prior outcome.
	ErrRetry = errors.New("effect: same-effect retry not allowed")
	// ErrAttempt rejects a missing, duplicate, or non-current attempt identifier.
	ErrAttempt = errors.New("effect: attempt mismatch")
	// ErrBasis rejects missing, incorrectly typed, bound, or reused supporting records.
	ErrBasis = errors.New("effect: basis mismatch")
	// ErrVersion prevents version wraparound from producing a stale CAS token.
	ErrVersion = errors.New("effect: version exhausted")
)

// New creates an empty Effect for the application's immutable Operation/Plan
// relationship. Blank references return ErrReference and no usable aggregate.
func New(identity Identity) (Effect, error) {
	if !identity.Valid() {
		return Effect{}, ErrReference
	}
	return Effect{identity: identity}, nil
}

// Identity returns a copy of the fixed Operation/Effect/Plan relationship.
func (e Effect) Identity() Identity { return e.identity }

// Version returns the proposal's version; it does not claim a durable DB commit.
func (e Effect) Version() int64 { return e.version }

// Attempts returns detached history in increasing attempt-number order.
func (e Effect) Attempts() []AttemptSnapshot {
	return append([]AttemptSnapshot(nil), e.attempts...)
}

// BeginAttempt proposes a new, unreserved attempt with a fresh identifier. After
// the first attempt it requires correctly based FailedNoEffect, or Cancelled
// without a marker. Current absence and other outcomes reject same-Effect retry.
// This local check grants no authority: every new attempt still needs fresh
// Guard/budget checks. The caller must reject attempts for any completed,
// rejected, cancelled, or superseded Operation, including authorization expiry
// or revocation and CR deletion/prune under the SecureWorkload contract.
// CancellationRecord carries no reason here: the caller must distinguish local
// recovery of a live Operation from cancellation that ends that Operation.
func (e Effect) BeginAttempt(id string) (Effect, error) {
	if !e.identity.Valid() || !reference(id) {
		return e, ErrReference
	}
	if e.version == math.MaxInt64 {
		return e, ErrVersion
	}
	for _, previous := range e.attempts {
		if previous.ID == id {
			return e, ErrAttempt
		}
	}
	if len(e.attempts) != 0 && !e.retryEligible(e.attempts[len(e.attempts)-1]) {
		return e, ErrRetry
	}
	next := e.copy()
	next.attempts = append(next.attempts, AttemptSnapshot{
		ID: id, Number: len(e.attempts) + 1, State: attempt.Proposed, Dispatch: NotCommitted,
	})
	next.version++
	return next, nil
}

// Advance proposes an event for the latest exact attempt. It derives the next
// state through the canonical FSM and requires the event's proper record kind,
// exact binding, and unused references. Errors return the original aggregate.
// Unknown/uncertain events carry no proof and cannot manufacture a terminal basis.
func (e Effect) Advance(id string, input Input) (Effect, error) {
	if !e.identity.Valid() {
		return e, ErrReference
	}
	if len(e.attempts) == 0 || e.attempts[len(e.attempts)-1].ID != id {
		return e, ErrAttempt
	}
	current := e.attempts[len(e.attempts)-1]
	state, err := attempt.Transition(current.State, input.Event)
	if err != nil {
		return e, err
	}
	if e.version == math.MaxInt64 || current.Version == math.MaxInt64 {
		return e, ErrVersion
	}
	if err := e.validateInput(current, input); err != nil {
		return e, err
	}
	next := e.copy()
	updated := &next.attempts[len(next.attempts)-1]
	updated.State = state
	updated.Version++
	switch input.Event {
	case attempt.GuardAllow:
		updated.Guard, updated.ReservationRef = input.Basis, input.ReservationRef
	case attempt.GuardDeny, attempt.GuardNoOp:
		updated.Guard = input.Basis
	case attempt.DispatchCommitted:
		updated.Command, updated.Dispatch = input.Basis, MayHaveBeenSent
	case attempt.ResponseReceived:
		updated.Receipt, updated.Dispatch = input.Basis, ResponseReceived
	}
	if state.Terminal() {
		updated.Outcome = input.Basis
	}
	next.version++
	return next, nil
}

func (e Effect) validateInput(current AttemptSnapshot, input Input) error {
	kind := requiredBasis(input.Event)
	if kind == "" {
		if input.Basis != (Basis{}) {
			return ErrBasis
		}
	} else if input.Basis.Kind != kind || !reference(input.Basis.Reference) ||
		input.Basis.Binding != (Binding{Identity: e.identity, AttemptID: current.ID}) {
		return fmt.Errorf("%w: event=%q", ErrBasis, input.Event)
	}
	if kind != "" && e.usedBasis(input.Basis) {
		return ErrBasis
	}
	if input.Event == attempt.GuardAllow {
		if !reference(input.ReservationRef) {
			return ErrReference
		}
		for _, previous := range e.attempts {
			if previous.ReservationRef == input.ReservationRef {
				return ErrBasis
			}
		}
	} else if input.ReservationRef != "" {
		return ErrBasis
	}
	if input.Event == attempt.CancelBeforeDispatch && current.State == attempt.Proposed &&
		(current.Dispatch != NotCommitted || current.ReservationRef != "" ||
			current.Command != (Basis{}) || current.Guard != (Basis{})) {
		return ErrBasis
	}
	if input.Event == attempt.DispatchCommitted &&
		(current.Dispatch != NotCommitted || current.Guard.Kind != GuardDecisionRecord ||
			!reference(current.ReservationRef)) {
		return ErrBasis
	}
	return nil
}

func requiredBasis(event attempt.Event) BasisKind {
	switch event {
	case attempt.GuardAllow, attempt.GuardDeny, attempt.GuardNoOp:
		return GuardDecisionRecord
	case attempt.CancelBeforeDispatch:
		return CancellationRecord
	case attempt.DispatchCommitted:
		return AuthorizedCommandRecord
	case attempt.ResponseReceived:
		return ReceiptRecord
	case attempt.NoEffectProven:
		return NoEffectProofRecord
	case attempt.EffectObserved:
		return WitnessEffectRecord
	case attempt.CurrentAbsenceObserved:
		return WitnessAbsenceRecord
	case attempt.EscalateReconciliation:
		return EscalationRecord
	default:
		return ""
	}
}

func (e Effect) retryEligible(previous AttemptSnapshot) bool {
	kind := NoEffectProofRecord
	switch previous.State {
	case attempt.FailedNoEffect:
	case attempt.Cancelled:
		if previous.Dispatch != NotCommitted {
			return false
		}
		kind = CancellationRecord
	default:
		return false
	}
	return previous.Outcome.Kind == kind && reference(previous.Outcome.Reference) &&
		previous.Outcome.Binding == (Binding{Identity: e.identity, AttemptID: previous.ID})
}

func (e Effect) usedBasis(basis Basis) bool {
	for _, previous := range e.attempts {
		for _, recorded := range []Basis{previous.Guard, previous.Command, previous.Receipt, previous.Outcome} {
			if recorded.Kind == basis.Kind && recorded.Reference == basis.Reference {
				return true
			}
		}
	}
	return false
}

func (e Effect) copy() Effect {
	e.attempts = append([]AttemptSnapshot(nil), e.attempts...)
	return e
}

func reference(value string) bool {
	return value != "" && strings.TrimSpace(value) == value
}
