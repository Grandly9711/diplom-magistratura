package application_test

import (
	"context"
	"errors"
	"math"
	"reflect"
	"slices"
	"testing"
	"time"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// finalizationReader supplies metadata, not authenticated SQL or verified crypto.
// Its deliberately shared Journal tests that returned observations cannot alter
// backing history. The read port exposes no commit or dispatch method.
type finalizationReader struct {
	snapshot app.WitnessFinalizationSnapshot
	failure  error
	after    func()
	calls    int
	ctx      context.Context
	key      app.AttemptKey
	gate     app.GateKey
	id       string
}

func (r *finalizationReader) LoadWitnessFinalization(ctx context.Context, key app.AttemptKey, gate app.GateKey, id string) (app.WitnessFinalizationSnapshot, error) {
	r.calls++
	r.ctx, r.key, r.gate, r.id = ctx, key, gate, id
	if r.after != nil {
		r.after()
	}
	return r.snapshot, r.failure
}

// finalizationFixture builds an independent exact journal and its derived
// projection. All references/checks are assertions; there is no real store.
func finalizationFixture(t *testing.T, absence, reconciling bool) (*finalizationReader, app.AttemptKey, app.GateKey) {
	t.Helper()
	s, _, key := fixture(t)
	id := "final-attempt"
	binding := effect.Binding{Identity: key.Identity, AttemptID: id}
	entries := []effect.JournalEntry{{Kind: effect.BeginAttemptEntry, AttemptID: id, EffectVersion: 1}}
	appendEntry := func(event attempt.Event, kind effect.BasisKind, ref, reservation string) {
		input := effect.Input{Event: event, ReservationRef: reservation}
		if kind != "" {
			input.Basis = effect.Basis{Kind: kind, Reference: ref, Binding: binding}
		}
		entries = append(entries, effect.JournalEntry{Kind: effect.AdvanceEntry, AttemptID: id,
			EffectVersion: int64(len(entries) + 1), AttemptVersion: int64(len(entries)), Input: input})
	}
	appendEntry(attempt.GuardAllow, effect.GuardDecisionRecord, "guard-1", "reservation-1")
	appendEntry(attempt.DispatchCommitted, effect.AuthorizedCommandRecord, "command-1", "")
	appendEntry(attempt.ResponseReceived, effect.ReceiptRecord, "receipt-1", "")
	beforeState := attempt.Verifying
	if reconciling {
		appendEntry(attempt.EvidenceUnavailable, "", "", "")
		appendEntry(attempt.ReconciliationStarted, "", "", "")
		beforeState = attempt.Reconciling
	}
	beforeEffect, beforeAttempt := int64(len(entries)), int64(len(entries)-1)
	event, kind, state := attempt.EffectObserved, effect.WitnessEffectRecord, attempt.Succeeded
	if absence {
		event, kind, state = attempt.CurrentAbsenceObserved, effect.WitnessAbsenceRecord, attempt.ReconciledAbsent
	}
	appendEntry(event, kind, "verification-1", "")
	var err error
	s.snapshot.Effect, err = effect.Replay(key.Identity, entries, int64(len(entries)))
	if err != nil {
		t.Fatal(err)
	}
	gate := app.GateKey{Store: key.Store, Cluster: "physical-cluster-1"}
	r := app.WitnessFinalizationRecord{Command: app.WitnessFinalizationCommand{
		ID: "finalization-1", Gate: gate, Scope: key.Scope, Identity: key.Identity, AttemptID: id,
		ExpectedOperationVersion: s.snapshot.Operation.Version, ExpectedEffectVersion: beforeEffect,
		ExpectedAttemptVersion: beforeAttempt, ExpectedAttemptState: beforeState, VerificationRef: "verification-1"},
		Outcome:           effect.Basis{Kind: kind, Reference: "verification-1", Binding: binding},
		SignatureCheckRef: "check-1", CheckedVerificationRef: "verification-1",
		ContentDigest: "stored-content-digest", CheckedContentDigest: "stored-content-digest",
		State: state, EffectVersion: beforeEffect + 1, AttemptVersion: beforeAttempt + 1,
		WorkerID: key.WorkerID, Epoch: key.Epoch, CommittedAt: time.Date(2026, 10, 16, 12, 0, 0, 0, time.UTC)}
	return &finalizationReader{snapshot: app.WitnessFinalizationSnapshot{Work: s.snapshot,
		Gate:    app.GateSnapshot{Key: gate, Generation: app.GateGeneration{Version: 2, AdmissionEpoch: 1}, Stage: app.GateOpen},
		Journal: entries, Record: r}}, key, gate
}

func finalizationQuery(t *testing.T, r *finalizationReader) *app.WitnessFinalizationQueryService {
	t.Helper()
	q, err := app.NewWitnessFinalizationQueryService(r, r.snapshot.Work.Key.Store)
	if err != nil {
		t.Fatal(err)
	}
	return q
}

func noFinalization(t *testing.T, got app.WitnessFinalizationReadResult) {
	t.Helper()
	if !reflect.DeepEqual(got, app.WitnessFinalizationReadResult{}) {
		t.Fatal("read error exposed finalization metadata")
	}
}

func TestWitnessFinalizationReadsExactHistoricalRecord(t *testing.T) {
	for _, absence := range []bool{false, true} {
		for _, reconciling := range []bool{false, true} {
			r, key, gate := finalizationFixture(t, absence, reconciling)
			before := r.snapshot
			ctx := context.WithValue(context.Background(), struct{}{}, "exact-context")
			got, err := finalizationQuery(t, r).ReadWitnessFinalization(ctx, key, gate, "final-attempt")
			if err != nil || got.Presence != app.WitnessFinalizationRecorded || got.AttemptPresence != app.AttemptRecorded ||
				got.AttemptID != "final-attempt" || got.Attempt != before.Work.Effect.Attempts()[0] || !reflect.DeepEqual(got.Snapshot, before) {
				t.Fatalf("exact historical finalization not returned: absence=%t reconciling=%t: %v", absence, reconciling, err)
			}
			if r.calls != 1 || r.ctx != ctx || r.key != key || r.gate != gate || r.id != "final-attempt" || !reflect.DeepEqual(r.snapshot, before) {
				t.Fatal("read changed history or lost exact port arguments")
			}
		}
	}
}

func TestWitnessFinalizationReadsClosedWorkWithNewCurrentKey(t *testing.T) {
	for _, stage := range []app.GateStage{app.GateClosed, app.GateQuiescing, app.GateSuspendedUntrusted} {
		t.Run(string(stage), func(t *testing.T) {
			r, old, gate := finalizationFixture(t, false, false)
			original := r.snapshot.Record
			current := old
			current.WorkerID, current.Epoch = "new-holder", old.Epoch+1
			r.snapshot.Work.Key = current
			r.snapshot.Work.Operation.Version++
			r.snapshot.Work.Operation.State = app.OperationSuperseded
			r.snapshot.Work.Operation.CancelRequested, r.snapshot.Work.Operation.Superseded = true, true
			r.snapshot.Gate.Stage = stage
			r.snapshot.Gate.Generation.Version++
			r.snapshot.Gate.IncidentRef = "later-incident"
			q := finalizationQuery(t, r)
			got, err := q.ReadWitnessFinalization(context.Background(), old, gate, "final-attempt")
			if !errors.Is(err, app.ErrSnapshot) {
				t.Fatalf("replaced access key exposed history: %v", err)
			}
			noFinalization(t, got)
			got, err = q.ReadWitnessFinalization(context.Background(), current, gate, "final-attempt")
			if err != nil || got.Snapshot.Record != original || got.Snapshot.Work.Key != current || r.calls != 2 {
				t.Fatalf("new current key lost historical command or actor: %v", err)
			}
		})
	}
}

// TestWitnessFinalizationActorClaimHistory checks structural claim chronology,
// not actor authentication. Every claim increases epoch in the same scope.
func TestWitnessFinalizationActorClaimHistory(t *testing.T) {
	for _, name := range []string{"future-epoch", "other-worker-same-epoch", "older-actor"} {
		t.Run(name, func(t *testing.T) {
			r, key, gate := finalizationFixture(t, false, false)
			switch name {
			case "future-epoch":
				r.snapshot.Record.Epoch = key.Epoch + 1
			case "other-worker-same-epoch":
				r.snapshot.Record.WorkerID = "other-holder-same-epoch"
			case "older-actor":
				key.Epoch++
				key.WorkerID = "new-current-holder"
				r.snapshot.Work.Key = key
			}
			got, err := finalizationQuery(t, r).ReadWitnessFinalization(context.Background(), key, gate, "final-attempt")
			if name == "older-actor" {
				if err != nil || got.Snapshot.Record != r.snapshot.Record {
					t.Fatalf("valid earlier actor was hidden or rewritten: %v", err)
				}
			} else {
				if !errors.Is(err, app.ErrSnapshot) {
					t.Fatalf("claim history inconsistent actor accepted: %v", err)
				}
				noFinalization(t, got)
			}
		})
	}
}

func TestWitnessFinalizationCheckBinding(t *testing.T) {
	for _, change := range []struct {
		name string
		edit func(*app.WitnessFinalizationRecord)
	}{
		{"foreign-proof", func(r *app.WitnessFinalizationRecord) { r.CheckedVerificationRef = "other-verification" }},
		{"foreign-digest", func(r *app.WitnessFinalizationRecord) { r.CheckedContentDigest = "other-content-digest" }},
		{"missing-check", func(r *app.WitnessFinalizationRecord) { r.SignatureCheckRef = "" }},
	} {
		t.Run(change.name, func(t *testing.T) {
			r, key, gate := finalizationFixture(t, false, false)
			change.edit(&r.snapshot.Record)
			got, err := finalizationQuery(t, r).ReadWitnessFinalization(context.Background(), key, gate, "final-attempt")
			if !errors.Is(err, app.ErrSnapshot) || r.calls != 1 {
				t.Fatalf("foreign or missing selected signature check accepted: %v", err)
			}
			noFinalization(t, got)
		})
	}
}

func TestWitnessFinalizationRejectsForeignRecordAndVersions(t *testing.T) {
	changes := []struct {
		name string
		edit func(*app.WitnessFinalizationRecord)
	}{
		{"command-id", func(r *app.WitnessFinalizationRecord) { r.Command.ID = "" }},
		{"store", func(r *app.WitnessFinalizationRecord) { r.Command.Gate.Store.UUID = "other-store" }},
		{"cluster", func(r *app.WitnessFinalizationRecord) { r.Command.Gate.Cluster = "other-cluster" }},
		{"domain", func(r *app.WitnessFinalizationRecord) { r.Command.Scope.ControlDomainID = "other-domain" }},
		{"placement", func(r *app.WitnessFinalizationRecord) { r.Command.Scope.PlacementID = "other-placement" }},
		{"scope", func(r *app.WitnessFinalizationRecord) { r.Command.Scope.CoordinationID = "other-scope" }},
		{"operation", func(r *app.WitnessFinalizationRecord) { r.Command.Identity.OperationID = "other-operation" }},
		{"effect", func(r *app.WitnessFinalizationRecord) { r.Command.Identity.EffectID = "other-effect" }},
		{"plan", func(r *app.WitnessFinalizationRecord) { r.Command.Identity.PlanID = "other-plan" }},
		{"attempt", func(r *app.WitnessFinalizationRecord) { r.Command.AttemptID = "other-attempt" }},
		{"verification", func(r *app.WitnessFinalizationRecord) { r.Command.VerificationRef = "other-proof" }},
		{"operation-version", func(r *app.WitnessFinalizationRecord) { r.Command.ExpectedOperationVersion++ }},
		{"negative-operation", func(r *app.WitnessFinalizationRecord) { r.Command.ExpectedOperationVersion = -1 }},
		{"effect-version", func(r *app.WitnessFinalizationRecord) { r.EffectVersion++ }},
		{"attempt-version", func(r *app.WitnessFinalizationRecord) { r.AttemptVersion++ }},
		{"effect-overflow", func(r *app.WitnessFinalizationRecord) { r.Command.ExpectedEffectVersion = math.MaxInt64 }},
		{"attempt-overflow", func(r *app.WitnessFinalizationRecord) { r.Command.ExpectedAttemptVersion = math.MaxInt64 }},
		{"wrong-predecessor", func(r *app.WitnessFinalizationRecord) { r.Command.ExpectedAttemptState = attempt.Reconciling }},
		{"outcome-kind", func(r *app.WitnessFinalizationRecord) { r.Outcome.Kind = effect.NoEffectProofRecord }},
		{"outcome-binding", func(r *app.WitnessFinalizationRecord) { r.Outcome.Binding.AttemptID = "other-attempt" }},
		{"outcome-ref", func(r *app.WitnessFinalizationRecord) { r.Outcome.Reference = "other-proof" }},
		{"terminal-state", func(r *app.WitnessFinalizationRecord) { r.State = attempt.ReconciledAbsent }},
		{"actor", func(r *app.WitnessFinalizationRecord) { r.WorkerID = "" }},
		{"actor-epoch", func(r *app.WitnessFinalizationRecord) { r.Epoch = 0 }},
		{"store-time", func(r *app.WitnessFinalizationRecord) { r.CommittedAt = time.Time{} }},
	}
	for _, change := range changes {
		t.Run(change.name, func(t *testing.T) {
			r, key, gate := finalizationFixture(t, false, false)
			change.edit(&r.snapshot.Record)
			got, err := finalizationQuery(t, r).ReadWitnessFinalization(context.Background(), key, gate, "final-attempt")
			if !errors.Is(err, app.ErrSnapshot) {
				t.Fatalf("foreign or inconsistent historical finalization accepted: %v", err)
			}
			noFinalization(t, got)
		})
	}
}

func TestWitnessFinalizationRequiresFullMatchingJournal(t *testing.T) {
	for _, change := range []string{"missing", "order", "extra-tail", "projection", "foreign-work", "foreign-parent"} {
		t.Run(change, func(t *testing.T) {
			r, key, gate := finalizationFixture(t, false, false)
			switch change {
			case "missing":
				r.snapshot.Journal = nil
			case "order":
				r.snapshot.Journal[1], r.snapshot.Journal[2] = r.snapshot.Journal[2], r.snapshot.Journal[1]
			case "extra-tail":
				r.snapshot.Journal = append(r.snapshot.Journal, effect.JournalEntry{Kind: "unknown-tail"})
			case "projection":
				other := slices.Clone(r.snapshot.Journal)
				other[1].Input.Basis.Reference = "other-guard"
				var err error
				r.snapshot.Work.Effect, err = effect.Replay(key.Identity, other, int64(len(other)))
				if err != nil {
					t.Fatal(err)
				}
			case "foreign-work":
				r.snapshot.Work.Key.Scope.CoordinationID = "other-scope"
			case "foreign-parent":
				r.snapshot.Gate.Key.Cluster = "other-cluster"
			}
			got, err := finalizationQuery(t, r).ReadWitnessFinalization(context.Background(), key, gate, "final-attempt")
			if err == nil {
				t.Fatal("incomplete journal or mismatched read context accepted")
			}
			noFinalization(t, got)
		})
	}
}

func TestWitnessFinalizationNotRecordedPreservesUnknown(t *testing.T) {
	r, key, gate := finalizationFixture(t, false, false)
	r.snapshot.Journal = slices.Clone(r.snapshot.Journal[:3])
	r.snapshot.Journal = append(r.snapshot.Journal, effect.JournalEntry{Kind: effect.AdvanceEntry,
		AttemptID: "final-attempt", EffectVersion: 4, AttemptVersion: 3, Input: effect.Input{Event: attempt.DispatchUncertain}})
	var err error
	r.snapshot.Work.Effect, err = effect.Replay(key.Identity, r.snapshot.Journal, 4)
	if err != nil {
		t.Fatal(err)
	}
	r.snapshot.Record = app.WitnessFinalizationRecord{}
	before := r.snapshot
	q := finalizationQuery(t, r)
	for _, id := range []string{"final-attempt", "missing-id"} {
		got, err := q.ReadWitnessFinalization(context.Background(), key, gate, id)
		if err != nil || got.Presence != app.WitnessFinalizationNotRecorded || !reflect.DeepEqual(got.Snapshot, before) {
			t.Fatalf("missing finalization erased uncertain history: %v", err)
		}
		if id == "final-attempt" && (got.AttemptPresence != app.AttemptRecorded || got.Attempt.State != attempt.Indeterminate || got.Attempt.Dispatch != effect.MayHaveBeenSent) {
			t.Fatal("missing completion became absence of a possible dispatch")
		}
		if id == "missing-id" && (got.AttemptPresence != app.AttemptNotRecorded || got.Attempt != (effect.AttemptSnapshot{})) {
			t.Fatal("missing Attempt was replaced with another Attempt")
		}
	}
	if _, err := app.ProposeAttempt(key, r.snapshot.Work, "new-attempt"); !errors.Is(err, effect.ErrRetry) {
		t.Fatalf("NotRecorded opened blind retry of UNKNOWN: %v", err)
	}
}

func TestWitnessFinalizationRejectsPartialAtomicRecord(t *testing.T) {
	for _, change := range []string{"missing-record", "partial-record", "missing-attempt"} {
		t.Run(change, func(t *testing.T) {
			r, key, gate := finalizationFixture(t, false, false)
			id := "final-attempt"
			switch change {
			case "missing-record":
				r.snapshot.Record = app.WitnessFinalizationRecord{}
			case "partial-record":
				r.snapshot.Record.Command.ID = ""
			case "missing-attempt":
				id = "different-attempt"
			}
			got, err := finalizationQuery(t, r).ReadWitnessFinalization(context.Background(), key, gate, id)
			if !errors.Is(err, app.ErrSnapshot) {
				t.Fatalf("partial terminal state/journal/proof accepted: %v", err)
			}
			noFinalization(t, got)
		})
	}
}

func TestWitnessFinalizationErrorsHaveZeroResultAndNoRetry(t *testing.T) {
	for _, change := range []string{"port-error", "cancel-before", "cancel-after"} {
		t.Run(change, func(t *testing.T) {
			r, key, gate := finalizationFixture(t, false, false)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			failure := errors.New("unavailable primary")
			want, calls := failure, 1
			switch change {
			case "port-error":
				r.failure = failure // A populated snapshot plus error must not escape.
			case "cancel-before":
				cancel()
				want, calls = context.Canceled, 0
			case "cancel-after":
				r.after, want = cancel, context.Canceled
			}
			got, err := finalizationQuery(t, r).ReadWitnessFinalization(ctx, key, gate, "final-attempt")
			if !errors.Is(err, want) || r.calls != calls {
				t.Fatalf("read error changed into success or automatically retried: %v", err)
			}
			noFinalization(t, got)
		})
	}
}

func TestWitnessFinalizationConfigurationAndRequestBeforeLoad(t *testing.T) {
	r, key, gate := finalizationFixture(t, false, false)
	if q, err := app.NewWitnessFinalizationQueryService(nil, key.Store); q != nil || !errors.Is(err, app.ErrConfiguration) {
		t.Fatal("missing finalization reader accepted")
	}
	if q, err := app.NewWitnessFinalizationQueryService(r, app.StoreIdentity{}); q != nil || !errors.Is(err, app.ErrConfiguration) {
		t.Fatal("missing pinned finalization store accepted")
	}
	for _, q := range []*app.WitnessFinalizationQueryService{nil, {}} {
		got, err := q.ReadWitnessFinalization(context.Background(), key, gate, "final-attempt")
		if !errors.Is(err, app.ErrConfiguration) {
			t.Fatal("unconfigured finalization query used port")
		}
		noFinalization(t, got)
	}
	q := finalizationQuery(t, r)
	for _, change := range []string{"store", "gate-store", "cluster", "claim", "id"} {
		badKey, badGate, id, want := key, gate, "final-attempt", app.ErrRequest
		switch change {
		case "store":
			badKey.Store.UUID, want = "foreign", app.ErrStoreIdentity
		case "gate-store":
			badGate.Store.SchemaVersion++
			want = app.ErrStoreIdentity
		case "cluster":
			badGate.Cluster = ""
		case "claim":
			badKey.Epoch = 0
		case "id":
			id = " padded"
		}
		got, err := q.ReadWitnessFinalization(context.Background(), badKey, badGate, id)
		if !errors.Is(err, want) {
			t.Fatalf("invalid finalization request reached store: %s: %v", change, err)
		}
		noFinalization(t, got)
	}
	if r.calls != 0 {
		t.Fatal("invalid request called finalization reader")
	}
}

func TestWitnessFinalizationReadsAfreshWithDetachedJournal(t *testing.T) {
	r, key, gate := finalizationFixture(t, false, false)
	before := r.snapshot
	before.Journal = slices.Clone(before.Journal)
	q := finalizationQuery(t, r)
	got, err := q.ReadWitnessFinalization(context.Background(), key, gate, "final-attempt")
	if err != nil {
		t.Fatal(err)
	}
	got.Snapshot.Journal[0].AttemptID = "caller-edit"
	got.Snapshot.Record.Command.ID = "caller-edit"
	got.Snapshot.Work.Operation.State = app.OperationActive
	got.Snapshot.Work.Effect.Attempts()[0].ID = "caller-edit"
	if !reflect.DeepEqual(before, r.snapshot) {
		t.Fatal("caller changed backing finalization/history through read result")
	}
	r.failure = errors.New("second read unavailable")
	got, err = q.ReadWitnessFinalization(context.Background(), key, gate, "final-attempt")
	if !errors.Is(err, r.failure) || r.calls != 2 {
		t.Fatalf("cached finalization hid a later read error: %v", err)
	}
	noFinalization(t, got)
}
