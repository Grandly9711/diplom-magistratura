package attempt_test

import (
	"errors"
	"testing"

	"pipeline-tool/internal/aprime/attempt"
)

// lifecycleEvents is the finite event alphabet used to search reachable local
// states. These tests do not model malicious proof verification or actual I/O.
var lifecycleEvents = []attempt.Event{
	attempt.GuardAllow, attempt.GuardDeny, attempt.GuardNoOp,
	attempt.CancelBeforeDispatch, attempt.DispatchCommitted,
	attempt.ResponseReceived, attempt.NoEffectProven, attempt.DispatchUncertain,
	attempt.EffectObserved, attempt.CurrentAbsenceObserved, attempt.EvidenceUnavailable,
	attempt.ReconciliationStarted, attempt.ObserveOrWait, attempt.StillUnknown,
	attempt.EscalateReconciliation,
}

// trace constructs a lifecycle through the public transition evaluator so that a
// terminal fixture cannot bypass the pre-dispatch or reconciliation steps.
func trace(t *testing.T, events ...attempt.Event) attempt.State {
	t.Helper()
	state := attempt.Proposed
	for _, event := range events {
		next, err := attempt.Transition(state, event)
		if err != nil {
			t.Fatalf("trace %q + %q: %v", state, event, err)
		}
		state = next
	}
	return state
}

// rejected checks both failure and state preservation: ignoring an error must
// not silently return a new proposed or terminal outcome.
func rejected(t *testing.T, state attempt.State, event attempt.Event) {
	t.Helper()
	next, err := attempt.Transition(state, event)
	if !errors.Is(err, attempt.ErrInvalidTransition) || next != state {
		t.Fatalf("forbidden %q + %q: state=%q err=%v", state, event, next, err)
	}
}

func TestNoRedispatchAfterPossibleDispatch(t *testing.T) {
	start := trace(t, attempt.GuardAllow, attempt.DispatchCommitted)
	if start != attempt.Executing {
		t.Fatalf("dispatch fixture reached %q", start)
	}
	queue := []attempt.State{start}
	seen := map[attempt.State]bool{start: true}
	for len(queue) != 0 {
		state := queue[0]
		queue = queue[1:]
		for _, event := range lifecycleEvents {
			next, err := attempt.Transition(state, event)
			if err != nil {
				rejected(t, state, event)
				continue
			}
			if next == attempt.Executing || next == attempt.Reserved || next == attempt.Proposed {
				t.Fatalf("redispatch reachable after marker: %q + %q -> %q", state, event, next)
			}
			if !seen[next] {
				seen[next] = true
				queue = append(queue, next)
			}
		}
	}
	for _, state := range []attempt.State{
		attempt.Verifying, attempt.Indeterminate, attempt.Reconciling,
		attempt.Succeeded, attempt.FailedNoEffect, attempt.ReconciledAbsent, attempt.AttentionRequired,
	} {
		if !seen[state] {
			t.Errorf("lifecycle search never exercised %q", state)
		}
	}
}

func TestCurrentAbsenceIsNotNoEffectProof(t *testing.T) {
	for _, prefix := range [][]attempt.Event{
		{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived},
		{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain, attempt.ReconciliationStarted},
	} {
		state := trace(t, prefix...)
		absent, err := attempt.Transition(state, attempt.CurrentAbsenceObserved)
		if err != nil || absent != attempt.ReconciledAbsent {
			t.Fatalf("current absence became %q, want reconciled_absent: %v", absent, err)
		}
		noEffect, err := attempt.Transition(state, attempt.NoEffectProven)
		if err != nil || noEffect != attempt.FailedNoEffect {
			t.Fatalf("authoritative no-effect became %q: %v", noEffect, err)
		}
		rejected(t, absent, attempt.NoEffectProven)
		rejected(t, absent, attempt.DispatchCommitted)
	}
}

func TestReceiptDoesNotFinalizeSuccess(t *testing.T) {
	state := trace(t, attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived)
	if state != attempt.Verifying || state.Terminal() {
		t.Fatalf("receipt finalized the attempt as %q", state)
	}
	rejected(t, state, attempt.ResponseReceived)
	state, err := attempt.Transition(state, attempt.EffectObserved)
	if err != nil || state != attempt.Succeeded {
		t.Fatalf("accepted effect observation: %q %v", state, err)
	}
}

func TestCancellationCannotErasePossibleDispatch(t *testing.T) {
	before := trace(t, attempt.GuardAllow, attempt.CancelBeforeDispatch)
	if before != attempt.Cancelled {
		t.Fatalf("pre-dispatch cancellation reached %q", before)
	}
	for _, prefix := range [][]attempt.Event{
		{attempt.GuardAllow, attempt.DispatchCommitted},
		{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived},
		{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain},
		{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain, attempt.ReconciliationStarted},
	} {
		state := trace(t, prefix...)
		rejected(t, state, attempt.CancelBeforeDispatch)
		rejected(t, state, attempt.GuardDeny)
	}
}

func TestTerminalOutcomesCannotBeOverwritten(t *testing.T) {
	traces := []struct {
		want   attempt.State
		events []attempt.Event
	}{
		{attempt.Denied, []attempt.Event{attempt.GuardDeny}},
		{attempt.NoOp, []attempt.Event{attempt.GuardNoOp}},
		{attempt.Cancelled, []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch}},
		{attempt.Succeeded, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.EffectObserved}},
		{attempt.FailedNoEffect, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven}},
		{attempt.ReconciledAbsent, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.CurrentAbsenceObserved}},
		{attempt.AttentionRequired, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain, attempt.ReconciliationStarted, attempt.EscalateReconciliation}},
	}
	for _, test := range traces {
		state := trace(t, test.events...)
		if state != test.want {
			t.Fatalf("terminal fixture reached %q, want %q", state, test.want)
		}
		if !state.Terminal() {
			t.Fatalf("final fixture %q is not terminal", state)
		}
		for _, event := range lifecycleEvents {
			rejected(t, state, event)
		}
	}
}

func TestLostEvidenceRemainsUncertain(t *testing.T) {
	state := trace(t, attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived,
		attempt.EvidenceUnavailable, attempt.ObserveOrWait, attempt.ReconciliationStarted, attempt.StillUnknown)
	if state != attempt.Indeterminate || state.Terminal() {
		t.Fatalf("lost evidence became %q", state)
	}
	rejected(t, state, attempt.DispatchCommitted)
	rejected(t, state, attempt.NoEffectProven)
}

func TestUnknownInputsFailClosed(t *testing.T) {
	for _, state := range []attempt.State{"", "unknown", "SUCCEEDED"} {
		if state.Terminal() {
			t.Errorf("unknown state %q is terminal", state)
		}
		for _, event := range lifecycleEvents {
			rejected(t, state, event)
		}
	}
	for _, event := range []attempt.Event{"", "retry", "http_504", "not_found", "advisor_dispatch", "succeeded"} {
		for _, state := range []attempt.State{attempt.Proposed, attempt.Reserved, attempt.Executing, attempt.Indeterminate} {
			rejected(t, state, event)
		}
	}
}
