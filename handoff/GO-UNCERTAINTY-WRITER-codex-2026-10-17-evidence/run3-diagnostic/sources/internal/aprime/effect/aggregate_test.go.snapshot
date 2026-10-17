package effect

import (
	"errors"
	"fmt"
	"math"
	"reflect"
	"testing"

	"pipeline-tool/internal/aprime/attempt"
)

// newEffect starts an isolated metadata fixture; it has no store or verifier.
func newEffect(t *testing.T) Effect {
	t.Helper()
	e, err := New(Identity{OperationID: "operation-1", EffectID: "effect-1", PlanID: "plan-1"})
	if err != nil {
		t.Fatal(err)
	}
	return e
}

// begin starts a proposed attempt and fails the fixture on an unexpected refusal.
func begin(t *testing.T, e Effect, id string) Effect {
	t.Helper()
	next, err := e.BeginAttempt(id)
	if err != nil {
		t.Fatal(err)
	}
	return next
}

// fact supplies explicit typed records for fixture events. The records are test
// assertions, not signatures or evidence accepted from an external principal.
func fact(e Effect, event attempt.Event) Input {
	current := e.Attempts()[len(e.Attempts())-1]
	kinds := map[attempt.Event]BasisKind{
		attempt.GuardAllow: GuardDecisionRecord, attempt.GuardDeny: GuardDecisionRecord,
		attempt.GuardNoOp: GuardDecisionRecord, attempt.CancelBeforeDispatch: CancellationRecord,
		attempt.DispatchCommitted: AuthorizedCommandRecord, attempt.ResponseReceived: ReceiptRecord,
		attempt.NoEffectProven: NoEffectProofRecord, attempt.EffectObserved: WitnessEffectRecord,
		attempt.CurrentAbsenceObserved: WitnessAbsenceRecord, attempt.EscalateReconciliation: EscalationRecord,
	}
	input := Input{Event: event}
	if kind := kinds[event]; kind != "" {
		input.Basis = Basis{Kind: kind, Reference: fmt.Sprintf("%s-%s", current.ID, event),
			Binding: Binding{Identity: e.Identity(), AttemptID: current.ID}}
	}
	if event == attempt.GuardAllow {
		input.ReservationRef = current.ID + "-reservation"
	}
	return input
}

// advance runs trusted fixture facts through the public proposal API.
func advance(t *testing.T, e Effect, events ...attempt.Event) Effect {
	t.Helper()
	for _, event := range events {
		id := e.Attempts()[len(e.Attempts())-1].ID
		next, err := e.Advance(id, fact(e, event))
		if err != nil {
			t.Fatalf("%s: %v", event, err)
		}
		e = next
	}
	return e
}

// expectUnchanged checks the returned proposal and original value against a
// detached pre-call history so an aliasing mutation cannot hide an error.
func expectUnchanged(t *testing.T, original, returned Effect, identity Identity, version int64, history []AttemptSnapshot) {
	t.Helper()
	for _, actual := range []Effect{original, returned} {
		if actual.Identity() != identity || actual.Version() != version || !reflect.DeepEqual(actual.Attempts(), history) {
			t.Fatalf("rejected proposal changed aggregate: %+v", actual)
		}
	}
}

func TestIdentityAndSnapshotsAreDetached(t *testing.T) {
	e := newEffect(t)
	identity := e.Identity()
	identity.PlanID = "another-plan"
	if e.Identity().PlanID != "plan-1" {
		t.Fatal("returned identity changed plan")
	}
	proposed := begin(t, e, "attempt-1")
	history := proposed.Attempts()
	history[0].State = attempt.FailedNoEffect
	history[0].ID = "forged"
	if got := proposed.Attempts()[0]; got.State != attempt.Proposed || got.ID != "attempt-1" {
		t.Fatalf("snapshot alias changed previous proposal: %+v", got)
	}
	reserved := advance(t, proposed, attempt.GuardAllow)
	executing := advance(t, reserved, attempt.DispatchCommitted)
	if len(e.Attempts()) != 0 || e.Version() != 0 {
		t.Fatal("BeginAttempt changed original aggregate")
	}
	if got := proposed.Attempts()[0]; got.State != attempt.Proposed || got.ID != "attempt-1" || got.Guard != (Basis{}) {
		t.Fatalf("snapshot alias changed previous proposal: %+v", got)
	}
	if got := reserved.Attempts()[0]; got.State != attempt.Reserved || got.Command != (Basis{}) || got.Dispatch != NotCommitted {
		t.Fatalf("Advance changed previous proposal: %+v", got)
	}
	history = executing.Attempts()
	history[0].Command.Binding.PlanID = "forged-plan"
	history[0].ReservationRef = "forged-reservation"
	if got := executing.Attempts()[0]; got.Command.Binding.PlanID != "plan-1" || got.ReservationRef != "attempt-1-reservation" {
		t.Fatalf("returned history changed aggregate: %+v", got)
	}
}

func TestReferencesAndAttemptIDsFailClosed(t *testing.T) {
	for _, bad := range []string{"", " ", "\n", " id", "id\t"} {
		for _, field := range []string{"operation", "effect", "plan"} {
			t.Run(field+fmt.Sprintf("-%q", bad), func(t *testing.T) {
				identity := newEffect(t).Identity()
				switch field {
				case "operation":
					identity.OperationID = bad
				case "effect":
					identity.EffectID = bad
				case "plan":
					identity.PlanID = bad
				}
				got, err := New(identity)
				if !errors.Is(err, ErrReference) || got.Identity() != (Identity{}) || got.Version() != 0 || len(got.Attempts()) != 0 {
					t.Fatalf("accepted invalid identity: %+v, %v", got, err)
				}
			})
		}
		e := newEffect(t)
		got, err := e.BeginAttempt(bad)
		if !errors.Is(err, ErrReference) {
			t.Fatalf("accepted invalid attempt ID %q: %v", bad, err)
		}
		expectUnchanged(t, e, got, e.Identity(), e.Version(), e.Attempts())
	}
	var zero Effect
	if _, err := zero.BeginAttempt("attempt-1"); !errors.Is(err, ErrReference) {
		t.Fatalf("zero aggregate accepted attempt: %v", err)
	}
	if _, err := zero.Advance("attempt-1", Input{}); !errors.Is(err, ErrReference) {
		t.Fatalf("zero aggregate accepted transition: %v", err)
	}
	e := newEffect(t)
	if _, err := e.Advance("attempt-1", Input{}); !errors.Is(err, ErrAttempt) {
		t.Fatalf("missing attempt accepted: %v", err)
	}
	e = advance(t, begin(t, e, "attempt-1"), attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven)
	if _, err := e.BeginAttempt("attempt-1"); !errors.Is(err, ErrAttempt) {
		t.Fatalf("duplicate attempt accepted: %v", err)
	}
}

func TestRetryEligibilityForEveryOutcome(t *testing.T) {
	allow := attempt.GuardAllow
	dispatch := attempt.DispatchCommitted
	response := attempt.ResponseReceived
	uncertain := attempt.DispatchUncertain
	reconcile := attempt.ReconciliationStarted
	tests := []struct {
		state    attempt.State
		events   []attempt.Event
		eligible bool
	}{
		{attempt.Proposed, nil, false},
		{attempt.Reserved, []attempt.Event{allow}, false},
		{attempt.Executing, []attempt.Event{allow, dispatch}, false},
		{attempt.Verifying, []attempt.Event{allow, dispatch, response}, false},
		{attempt.Indeterminate, []attempt.Event{allow, dispatch, uncertain}, false},
		{attempt.Reconciling, []attempt.Event{allow, dispatch, uncertain, reconcile}, false},
		{attempt.Succeeded, []attempt.Event{allow, dispatch, response, attempt.EffectObserved}, false},
		{attempt.ReconciledAbsent, []attempt.Event{allow, dispatch, response, attempt.CurrentAbsenceObserved}, false},
		{attempt.Denied, []attempt.Event{attempt.GuardDeny}, false},
		{attempt.NoOp, []attempt.Event{attempt.GuardNoOp}, false},
		{attempt.AttentionRequired, []attempt.Event{allow, dispatch, uncertain, reconcile, attempt.EscalateReconciliation}, false},
		{attempt.FailedNoEffect, []attempt.Event{allow, dispatch, attempt.NoEffectProven}, true},
		{attempt.Cancelled, []attempt.Event{allow, attempt.CancelBeforeDispatch}, true},
	}
	for _, test := range tests {
		t.Run(string(test.state), func(t *testing.T) {
			e := advance(t, begin(t, newEffect(t), "attempt-1"), test.events...)
			if got := e.Attempts()[0].State; got != test.state {
				t.Fatalf("fixture outcome = %s, want %s", got, test.state)
			}
			history, version := e.Attempts(), e.Version()
			next, err := e.BeginAttempt("attempt-2")
			if !test.eligible {
				if !errors.Is(err, ErrRetry) {
					t.Fatalf("unsafe retry accepted from %s: %v", test.state, err)
				}
				expectUnchanged(t, e, next, e.Identity(), version, history)
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			got := next.Attempts()
			if len(got) != 2 || got[0] != history[0] || got[1] != (AttemptSnapshot{ID: "attempt-2", Number: 2, State: attempt.Proposed, Dispatch: NotCommitted}) || next.Version() != version+1 {
				t.Fatalf("retry rewrote history or inherited authority: %+v", got)
			}
		})
	}
}

func TestBasisMustMatchEventAndExactBinding(t *testing.T) {
	allow, dispatch, response := attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived
	tests := []struct {
		event  attempt.Event
		before []attempt.Event
	}{
		{allow, nil}, {attempt.GuardDeny, nil}, {attempt.GuardNoOp, nil},
		{attempt.CancelBeforeDispatch, []attempt.Event{allow}},
		{dispatch, []attempt.Event{allow}},
		{response, []attempt.Event{allow, dispatch}},
		{attempt.NoEffectProven, []attempt.Event{allow, dispatch}},
		{attempt.EffectObserved, []attempt.Event{allow, dispatch, response}},
		{attempt.CurrentAbsenceObserved, []attempt.Event{allow, dispatch, response}},
		{attempt.EscalateReconciliation, []attempt.Event{allow, dispatch, attempt.DispatchUncertain, attempt.ReconciliationStarted}},
	}
	changes := []struct {
		name   string
		change func(*Basis)
	}{
		{"missing", func(b *Basis) { *b = Basis{} }},
		{"unknown-kind", func(b *Basis) { b.Kind = "unknown" }},
		{"wrong-kind", func(b *Basis) {
			if b.Kind == ReceiptRecord {
				b.Kind = WitnessEffectRecord
			} else {
				b.Kind = ReceiptRecord
			}
		}},
		{"empty-reference", func(b *Basis) { b.Reference = "" }},
		{"blank-reference", func(b *Basis) { b.Reference = " " }},
		{"untrimmed-reference", func(b *Basis) { b.Reference = " record" }},
		{"wrong-operation", func(b *Basis) { b.Binding.OperationID = "another-operation" }},
		{"wrong-effect", func(b *Basis) { b.Binding.EffectID = "another-effect" }},
		{"wrong-plan", func(b *Basis) { b.Binding.PlanID = "another-plan" }},
		{"wrong-attempt", func(b *Basis) { b.Binding.AttemptID = "another-attempt" }},
	}
	for _, test := range tests {
		for _, change := range changes {
			t.Run(string(test.event)+"/"+change.name, func(t *testing.T) {
				e := advance(t, begin(t, newEffect(t), "attempt-1"), test.before...)
				input := fact(e, test.event)
				change.change(&input.Basis)
				history, version := e.Attempts(), e.Version()
				next, err := e.Advance("attempt-1", input)
				if !errors.Is(err, ErrBasis) {
					t.Fatalf("invalid basis accepted: %+v, %v", input, err)
				}
				expectUnchanged(t, e, next, e.Identity(), version, history)
			})
		}
	}
}

func TestRetryRequiresFreshGuardAndReservation(t *testing.T) {
	e := advance(t, begin(t, newEffect(t), "attempt-1"), attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.NoEffectProven)
	previous := e.Attempts()[0]
	e = begin(t, e, "attempt-2")
	for _, test := range []struct {
		name   string
		change func(*Input)
		want   error
	}{
		{"missing-reservation", func(i *Input) { i.ReservationRef = "" }, ErrReference},
		{"blank-reservation", func(i *Input) { i.ReservationRef = " " }, ErrReference},
		{"old-reservation", func(i *Input) { i.ReservationRef = previous.ReservationRef }, ErrBasis},
		{"old-guard", func(i *Input) { i.Basis.Reference = previous.Guard.Reference }, ErrBasis},
	} {
		t.Run(test.name, func(t *testing.T) {
			input := fact(e, attempt.GuardAllow)
			test.change(&input)
			history := e.Attempts()
			next, err := e.Advance("attempt-2", input)
			if !errors.Is(err, test.want) {
				t.Fatalf("stale or missing reservation/Guard accepted: %v", err)
			}
			expectUnchanged(t, e, next, e.Identity(), e.Version(), history)
		})
	}
	if _, err := e.Advance("attempt-2", fact(e, attempt.DispatchCommitted)); !errors.Is(err, attempt.ErrInvalidTransition) {
		t.Fatalf("new attempt inherited old dispatch authority: %v", err)
	}
	e = advance(t, e, attempt.GuardAllow)
	command := fact(e, attempt.DispatchCommitted)
	command.Basis.Reference = previous.Command.Reference
	if _, err := e.Advance("attempt-2", command); !errors.Is(err, ErrBasis) {
		t.Fatalf("rebound old dispatch command accepted: %v", err)
	}
	e = advance(t, e, attempt.DispatchCommitted)
	receipt := fact(e, attempt.ResponseReceived)
	receipt.Basis.Reference = previous.Receipt.Reference
	if _, err := e.Advance("attempt-2", receipt); !errors.Is(err, ErrBasis) {
		t.Fatalf("rebound old receipt accepted: %v", err)
	}
	e = advance(t, e, attempt.ResponseReceived)
	input := fact(e, attempt.NoEffectProven)
	input.Basis.Reference = previous.Outcome.Reference
	if _, err := e.Advance("attempt-2", input); !errors.Is(err, ErrBasis) {
		t.Fatalf("rebound old no-effect proof accepted: %v", err)
	}
	e = advance(t, e, attempt.NoEffectProven)
	if len(begin(t, e, "attempt-3").Attempts()) != 3 {
		t.Fatal("fresh independently based retry refused")
	}
}

// TestHistoryRulesSpanEveryPreviousAttempt rejects retries based on the first
// attempt and reuse of records from non-adjacent history (review EA-01). These
// metadata fixtures have no authority; errors must preserve the whole value.
func TestHistoryRulesSpanEveryPreviousAttempt(t *testing.T) {
	first := advance(t, begin(t, newEffect(t), "attempt-1"), attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.NoEffectProven)
	old := first.Attempts()[0]
	for _, open := range []struct {
		state  attempt.State
		events []attempt.Event
	}{
		{attempt.Proposed, nil},
		{attempt.Reserved, []attempt.Event{attempt.GuardAllow}},
		{attempt.Executing, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted}},
		{attempt.Indeterminate, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain}},
	} {
		t.Run("latest-"+string(open.state), func(t *testing.T) {
			e := advance(t, begin(t, first, "attempt-2"), open.events...)
			history, version := e.Attempts(), e.Version()
			if got := history[1].State; got != open.state {
				t.Fatalf("fixture state = %s, want %s", got, open.state)
			}
			next, err := e.BeginAttempt("attempt-3")
			if !errors.Is(err, ErrRetry) {
				t.Fatalf("second open attempt accepted while attempt-2 is %s: %v", open.state, err)
			}
			expectUnchanged(t, e, next, e.Identity(), version, history)
		})
	}
	second := advance(t, begin(t, first, "attempt-2"), attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven)
	history := second.Attempts()
	next, err := second.BeginAttempt("attempt-1")
	if !errors.Is(err, ErrAttempt) {
		t.Fatalf("ID of a non-latest attempt reused: %v", err)
	}
	expectUnchanged(t, second, next, second.Identity(), second.Version(), history)
	third := begin(t, second, "attempt-3")
	for _, change := range []struct {
		name   string
		change func(*Input)
	}{
		{"attempt-1-reservation", func(i *Input) { i.ReservationRef = old.ReservationRef }},
		{"attempt-1-guard", func(i *Input) { i.Basis.Reference = old.Guard.Reference }},
	} {
		t.Run(change.name, func(t *testing.T) {
			input := fact(third, attempt.GuardAllow)
			change.change(&input)
			history := third.Attempts()
			next, err := third.Advance("attempt-3", input)
			if !errors.Is(err, ErrBasis) {
				t.Fatalf("%s reused two attempts later: %v", change.name, err)
			}
			expectUnchanged(t, third, next, third.Identity(), third.Version(), history)
		})
	}
	for _, test := range []struct {
		event  attempt.Event
		before []attempt.Event
		old    Basis
	}{
		{attempt.DispatchCommitted, []attempt.Event{attempt.GuardAllow}, old.Command},
		{attempt.ResponseReceived, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted}, old.Receipt},
		{attempt.NoEffectProven, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted}, old.Outcome},
	} {
		t.Run("attempt-1-"+string(test.event), func(t *testing.T) {
			e := advance(t, third, test.before...)
			input := fact(e, test.event)
			input.Basis.Reference = test.old.Reference
			history := e.Attempts()
			next, err := e.Advance("attempt-3", input)
			if !errors.Is(err, ErrBasis) {
				t.Fatalf("attempt-1 %s reused two attempts later: %v", test.event, err)
			}
			expectUnchanged(t, e, next, e.Identity(), e.Version(), history)
		})
	}
}

// TestGuardOutcomesKeepTheirBasis observes terminal Guard decisions directly
// (review EA-02); retry denial alone cannot detect a lost outcome record.
func TestGuardOutcomesKeepTheirBasis(t *testing.T) {
	for _, event := range []attempt.Event{attempt.GuardDeny, attempt.GuardNoOp} {
		t.Run(string(event), func(t *testing.T) {
			e := begin(t, newEffect(t), "attempt-1")
			input := fact(e, event)
			got := advance(t, e, event).Attempts()[0]
			if got.Outcome != input.Basis || got.Guard != input.Basis || got.ReservationRef != "" || got.Dispatch != NotCommitted {
				t.Fatalf("%s lost its terminal basis: %+v", event, got)
			}
		})
	}
}

func TestHistoricalAttemptCannotBeAdvanced(t *testing.T) {
	e := advance(t, begin(t, newEffect(t), "attempt-1"), attempt.GuardAllow, attempt.CancelBeforeDispatch)
	late := fact(e, attempt.DispatchCommitted)
	e = begin(t, e, "attempt-2")
	for _, id := range []string{"attempt-1", "unknown", ""} {
		history := e.Attempts()
		next, err := e.Advance(id, late)
		if !errors.Is(err, ErrAttempt) {
			t.Fatalf("non-current attempt accepted %q: %v", id, err)
		}
		expectUnchanged(t, e, next, e.Identity(), e.Version(), history)
	}
}

func TestUncertaintyPreservesDispatchAndCannotCarryProof(t *testing.T) {
	e := advance(t, begin(t, newEffect(t), "attempt-1"), attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived)
	receipt := e.Attempts()[0].Receipt
	if receipt.Kind != ReceiptRecord || e.Attempts()[0].Outcome != (Basis{}) || e.Attempts()[0].State != attempt.Verifying {
		t.Fatal("receipt became a final outcome")
	}
	for _, event := range []attempt.Event{attempt.EvidenceUnavailable, attempt.ObserveOrWait, attempt.ReconciliationStarted, attempt.StillUnknown} {
		input := fact(e, event)
		input.Basis = receipt
		if _, err := e.Advance("attempt-1", input); !errors.Is(err, ErrBasis) {
			t.Fatalf("uncertain event accepted proof %s: %v", event, err)
		}
		input.Basis = Basis{}
		input.ReservationRef = "unexpected-reservation"
		if _, err := e.Advance("attempt-1", input); !errors.Is(err, ErrBasis) {
			t.Fatalf("uncertain event accepted reservation %s: %v", event, err)
		}
		e = advance(t, e, event)
		got := e.Attempts()[0]
		if got.Dispatch != ResponseReceived || got.Receipt != receipt || got.Outcome != (Basis{}) {
			t.Fatalf("uncertainty erased dispatch history: %+v", got)
		}
		if _, err := e.BeginAttempt("attempt-2"); !errors.Is(err, ErrRetry) {
			t.Fatalf("uncertainty allowed retry: %v", err)
		}
	}
	if _, err := e.Advance("attempt-1", fact(e, attempt.CancelBeforeDispatch)); !errors.Is(err, attempt.ErrInvalidTransition) {
		t.Fatalf("cancel erased possible dispatch: %v", err)
	}
	if _, err := e.Advance("attempt-1", fact(e, attempt.DispatchCommitted)); !errors.Is(err, attempt.ErrInvalidTransition) {
		t.Fatalf("redispatch accepted: %v", err)
	}
}

func TestBoundOutcomesAndDispatchHistory(t *testing.T) {
	for _, final := range []attempt.Event{attempt.EffectObserved, attempt.NoEffectProven, attempt.CurrentAbsenceObserved, attempt.EscalateReconciliation} {
		t.Run(string(final), func(t *testing.T) {
			e := advance(t, begin(t, newEffect(t), "attempt-1"), attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain, attempt.ReconciliationStarted)
			input := fact(e, final)
			next, err := e.Advance("attempt-1", input)
			if err != nil {
				t.Fatal(err)
			}
			got := next.Attempts()[0]
			if !got.State.Terminal() || got.Outcome != input.Basis || got.Dispatch != MayHaveBeenSent || got.Command.Kind != AuthorizedCommandRecord {
				t.Fatalf("final outcome lost basis or dispatch: %+v", got)
			}
			history := next.Attempts()
			again, err := next.Advance("attempt-1", fact(next, final))
			if !errors.Is(err, attempt.ErrInvalidTransition) {
				t.Fatalf("terminal outcome overwritten: %v", err)
			}
			expectUnchanged(t, next, again, next.Identity(), next.Version(), history)
		})
	}
}

func TestVersionsCountSuccessfulProposalsOnly(t *testing.T) {
	e := begin(t, newEffect(t), "attempt-1")
	if e.Version() != 1 || e.Attempts()[0].Version != 0 {
		t.Fatal("initial proposal version mismatch")
	}
	for index, event := range []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain, attempt.ObserveOrWait, attempt.ObserveOrWait} {
		e = advance(t, e, event)
		if e.Version() != int64(index+2) || e.Attempts()[0].Version != int64(index+1) {
			t.Fatal("successful proposal did not advance versions")
		}
		history := e.Attempts()
		next, err := e.Advance("attempt-1", Input{Event: "unknown"})
		if !errors.Is(err, attempt.ErrInvalidTransition) {
			t.Fatalf("unknown event accepted: %v", err)
		}
		expectUnchanged(t, e, next, e.Identity(), e.Version(), history)
	}
}

func TestVersionOverflowFailsClosed(t *testing.T) {
	// Private-field injection tests exhausted counters without inventing a public
	// persistence/restoration API or claiming that malformed DB rows are checked.
	for _, field := range []string{"effect", "attempt"} {
		t.Run(field, func(t *testing.T) {
			e := begin(t, newEffect(t), "attempt-1")
			if field == "effect" {
				e.version = math.MaxInt64
			} else {
				e.attempts[0].Version = math.MaxInt64
			}
			history := e.Attempts()
			next, err := e.Advance("attempt-1", fact(e, attempt.GuardAllow))
			if !errors.Is(err, ErrVersion) {
				t.Fatalf("version overflow accepted: %v", err)
			}
			expectUnchanged(t, e, next, e.Identity(), e.Version(), history)
		})
	}
	e := newEffect(t)
	e.version = math.MaxInt64
	next, err := e.BeginAttempt("attempt-1")
	if !errors.Is(err, ErrVersion) {
		t.Fatalf("new attempt overflow accepted: %v", err)
	}
	expectUnchanged(t, e, next, e.Identity(), e.Version(), e.Attempts())
}
