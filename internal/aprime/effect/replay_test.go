package effect

import (
	"errors"
	"reflect"
	"testing"

	"pipeline-tool/internal/aprime/attempt"
)

// replayFixture records exact inputs alongside independent live proposals.
// References are synthetic metadata, not verified proof or persisted authority.
func replayFixture(t *testing.T, events ...attempt.Event) (Effect, []JournalEntry) {
	t.Helper()
	e := begin(t, newEffect(t), "attempt-1")
	entries := []JournalEntry{{Kind: BeginAttemptEntry, AttemptID: "attempt-1", EffectVersion: 1}}
	for _, event := range events {
		input := fact(e, event)
		next, err := e.Advance("attempt-1", input)
		if err != nil {
			t.Fatal(err)
		}
		e = next
		entries = append(entries, JournalEntry{Kind: AdvanceEntry, AttemptID: "attempt-1",
			EffectVersion: e.Version(), AttemptVersion: e.Attempts()[0].Version, Input: input})
	}
	return e, entries
}

func TestReplayExactHistoryAndRetry(t *testing.T) {
	first, entries := replayFixture(t, attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
		attempt.ReconciliationStarted, attempt.StillUnknown, attempt.ReconciliationStarted, attempt.NoEffectProven)
	want := begin(t, first, "attempt-2")
	entries = append(entries, JournalEntry{Kind: BeginAttemptEntry, AttemptID: "attempt-2", EffectVersion: want.Version()})
	original := append([]JournalEntry(nil), entries...)
	got, err := Replay(want.Identity(), entries, want.Version())
	if err != nil || !reflect.DeepEqual(want, got) {
		t.Fatalf("replay lost exact history or retry projection: %v", err)
	}
	if !reflect.DeepEqual(original, entries) {
		t.Fatal("replay changed source journal")
	}
	entries[1].Input.Basis.Reference = "edited-after-replay"
	if !reflect.DeepEqual(want, got) {
		t.Fatal("source journal mutation changed replayed aggregate")
	}
	if got.Attempts()[0].Dispatch != MayHaveBeenSent || got.Attempts()[1].Dispatch != NotCommitted {
		t.Fatal("replay erased prior dispatch or granted a marker to the new attempt")
	}
}

func TestReplayEmptyEffect(t *testing.T) {
	want := newEffect(t)
	got, err := Replay(want.Identity(), nil, 0)
	if err != nil || !reflect.DeepEqual(want, got) {
		t.Fatalf("empty journal did not preserve empty Effect: %v", err)
	}
}

// TestProposedCancellationReplay checks the owner-approved pre-reserve edge:
// an exact cancellation record replays, opens a fresh Attempt, and grants no
// reservation or dispatch to that new Attempt. SQL validates reason/authority.
func TestProposedCancellationReplay(t *testing.T) {
	first, entries := replayFixture(t, attempt.CancelBeforeDispatch)
	want := begin(t, first, "attempt-2")
	entries = append(entries, JournalEntry{Kind: BeginAttemptEntry, AttemptID: "attempt-2", EffectVersion: want.Version()})
	got, err := Replay(want.Identity(), entries, want.Version())
	if err != nil || !reflect.DeepEqual(got, want) {
		t.Fatalf("proposed cancellation journal did not replay: %v", err)
	}
	if got.Attempts()[0].Dispatch != NotCommitted || got.Attempts()[0].ReservationRef != "" {
		t.Fatal("pre-reserve cancellation acquired a reservation or marker")
	}
	if _, err := got.Advance("attempt-2", fact(got, attempt.DispatchCommitted)); !errors.Is(err, attempt.ErrInvalidTransition) {
		t.Fatalf("new Attempt reused cancelled approval: %v", err)
	}
	for _, decision := range []attempt.Event{attempt.GuardDeny, attempt.GuardNoOp} {
		terminal := advance(t, begin(t, newEffect(t), "attempt-1"), decision)
		if _, err := terminal.Advance("attempt-1", fact(terminal, attempt.CancelBeforeDispatch)); !errors.Is(err, attempt.ErrInvalidTransition) {
			t.Fatalf("cancellation bypassed %s: %v", decision, err)
		}
	}
}

func TestReplayLifecycleProofs(t *testing.T) {
	for _, test := range []struct {
		name   string
		events []attempt.Event
	}{
		{"succeeded", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.EffectObserved}},
		{"current-absence", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.CurrentAbsenceObserved}},
		{"denied", []attempt.Event{attempt.GuardDeny}},
		{"noop", []attempt.Event{attempt.GuardNoOp}},
		{"cancelled", []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch}},
		{"attention", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain, attempt.ReconciliationStarted, attempt.EscalateReconciliation}},
		{"unavailable", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.EvidenceUnavailable}},
	} {
		t.Run(test.name, func(t *testing.T) {
			want, entries := replayFixture(t, test.events...)
			got, err := Replay(want.Identity(), entries, want.Version())
			if err != nil || !reflect.DeepEqual(want, got) {
				t.Fatalf("replay lost lifecycle proof or dispatch history: %v", err)
			}
		})
	}
}

// These distinct valid logs deliberately have an identical aggregate projection.
// Replay must consume the supplied events; a snapshot cannot select a history.
func TestReplayDistinctJournalsShareProjection(t *testing.T) {
	first, a := replayFixture(t, attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
		attempt.ReconciliationStarted, attempt.StillUnknown, attempt.ReconciliationStarted, attempt.NoEffectProven)
	second, b := replayFixture(t, attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
		attempt.ObserveOrWait, attempt.ObserveOrWait, attempt.ReconciliationStarted, attempt.NoEffectProven)
	if reflect.DeepEqual(a, b) || !reflect.DeepEqual(first, second) {
		t.Fatal("fixture no longer demonstrates snapshot ambiguity")
	}
	for _, entries := range [][]JournalEntry{a, b} {
		got, err := Replay(first.Identity(), entries, first.Version())
		if err != nil || !reflect.DeepEqual(first, got) {
			t.Fatalf("exact basis-free journal did not replay: %v", err)
		}
	}
}

func TestReplayRejectsMalformedJournal(t *testing.T) {
	want, valid := replayFixture(t, attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
		attempt.ReconciliationStarted, attempt.StillUnknown, attempt.ReconciliationStarted, attempt.NoEffectProven)
	tests := []struct {
		name  string
		edit  func(*Identity, *[]JournalEntry, *int64)
		cause error
	}{
		{"identity", func(i *Identity, _ *[]JournalEntry, _ *int64) { i.PlanID = "" }, ErrReference},
		{"unknown-kind", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[4].Kind = "invented" }, nil},
		{"begin-with-input", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[0].Input = (*e)[1].Input }, nil},
		{"effect-version-gap", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[4].EffectVersion++ }, nil},
		{"attempt-version-gap", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[4].AttemptVersion++ }, nil},
		{"begin-attempt-version", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[0].AttemptVersion = 1 }, nil},
		{"committed-version", func(_ *Identity, _ *[]JournalEntry, v *int64) { *v++ }, nil},
		{"negative-version", func(_ *Identity, _ *[]JournalEntry, v *int64) { *v = -1 }, nil},
		{"truncated-tail", func(_ *Identity, e *[]JournalEntry, _ *int64) { *e = (*e)[:len(*e)-1] }, nil},
		{"deleted-wait", func(_ *Identity, e *[]JournalEntry, _ *int64) { *e = append((*e)[:5], (*e)[6:]...) }, nil},
		{"reordered-events", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[4], (*e)[5] = (*e)[5], (*e)[4] }, attempt.ErrInvalidTransition},
		{"advance-before-begin", func(_ *Identity, e *[]JournalEntry, _ *int64) { *e = (*e)[1:] }, ErrAttempt},
		{"unknown-event", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[4].Input.Event = "invented" }, attempt.ErrInvalidTransition},
		{"foreign-attempt", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[4].AttemptID = "foreign" }, ErrAttempt},
		{"foreign-basis", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[7].Input.Basis.Binding.PlanID = "foreign" }, ErrBasis},
		{"untyped-proof", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[7].Input.Basis.Kind = WitnessAbsenceRecord }, ErrBasis},
		{"proof-on-wait", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[5].Input.Basis = (*e)[7].Input.Basis }, ErrBasis},
		{"missing-reservation", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[1].Input.ReservationRef = "" }, ErrReference},
		{"reservation-on-wait", func(_ *Identity, e *[]JournalEntry, _ *int64) { (*e)[5].Input.ReservationRef = "extra" }, ErrBasis},
		{"blind-retry", func(_ *Identity, e *[]JournalEntry, _ *int64) {
			*e = append((*e)[:4], JournalEntry{Kind: BeginAttemptEntry, AttemptID: "attempt-2", EffectVersion: 5})
		}, ErrRetry},
		{"duplicate-begin", func(_ *Identity, e *[]JournalEntry, _ *int64) {
			*e = append(*e, JournalEntry{Kind: BeginAttemptEntry, AttemptID: "attempt-1", EffectVersion: 9})
		}, ErrAttempt},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			identity, entries, version := want.Identity(), append([]JournalEntry(nil), valid...), want.Version()
			test.edit(&identity, &entries, &version)
			original := append([]JournalEntry(nil), entries...)
			got, err := Replay(identity, entries, version)
			if !errors.Is(err, ErrJournal) || (test.cause != nil && !errors.Is(err, test.cause)) {
				t.Fatalf("replay admitted malformed journal or lost error identity: %v", err)
			}
			if !reflect.DeepEqual(Effect{}, got) {
				t.Fatal("failed replay exposed usable prefix")
			}
			if !reflect.DeepEqual(original, entries) {
				t.Fatal("failed replay changed source journal")
			}
		})
	}
}
