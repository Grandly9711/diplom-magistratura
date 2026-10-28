package uncertainty_test

import (
	"context"
	"errors"
	"reflect"
	"testing"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/uncertainty"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

var lost = errors.New("fixture lost completion")

// fixtureStore observes orchestration only. Its hooks model a stale read and
// ambiguous writer completion, not database locks, credentials or a lease clock.
type fixtureStore struct {
	snapshot  app.AttemptSnapshot
	reads     int
	calls     []uncertainty.Commit
	readErr   error
	afterRead func()
	write     func(uncertainty.Commit) error
}

func (f *fixtureStore) LoadAttempt(context.Context, app.AttemptKey) (app.AttemptSnapshot, error) {
	f.reads++
	s := f.snapshot
	if f.afterRead != nil {
		f.afterRead()
	}
	return s, f.readErr
}

func (f *fixtureStore) RecordDispatchUncertainty(_ context.Context, c uncertainty.Commit) error {
	f.calls = append(f.calls, c)
	if f.write != nil {
		return f.write(c)
	}
	return nil
}

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func fixture(t *testing.T) (*fixtureStore, *uncertainty.Service, uncertainty.Request) {
	t.Helper()
	k := app.AttemptKey{Store: app.StoreIdentity{UUID: "store", SchemaVersion: 1, CanonicalizationVersion: 2},
		Scope:    app.Scope{ControlDomainID: "domain", PlacementID: "placement", CoordinationID: "scope"},
		WorkerID: "worker", Epoch: 7, Identity: effect.Identity{OperationID: "op", EffectID: "effect", PlanID: "plan"}}
	targetSpec, err := target.New(target.Fields{ClusterIdentity: "registered-identity", Namespace: "workloads", APIVersion: "apps/v1", Kind: "Deployment", Name: "service", Container: "app"})
	must(t, err)
	p, err := plan.NewCreate(plan.Metadata{Identity: k.Identity, Target: targetSpec, IntentRef: "intent", IntentRevision: 4,
		PrincipalRef: "principal", ClientRequestID: "request", Transport: plan.DirectMTLS, OwnerRef: "owner", ArtifactAuthorizationRef: "authorization", DesiredStateRef: "desired"},
		plan.AbsenceSnapshot{Target: targetSpec, ObservationRef: "absence"})
	must(t, err)
	e, err := effect.New(k.Identity)
	must(t, err)
	f := &fixtureStore{snapshot: app.AttemptSnapshot{Key: k, Plan: p, Effect: e,
		Placement: app.Placement{ClusterIdentity: "registered-identity", Namespace: "workloads", Deployment: "service"},
		Operation: app.OperationSnapshot{ID: "op", Version: 37, State: app.OperationActive,
			Intent: app.AcceptedIntent{Target: targetSpec, IntentRef: "intent", IntentRevision: 4, PrincipalRef: "principal", ClientRequestID: "request",
				Transport: plan.DirectMTLS, OwnerRef: "owner", ArtifactAuthorizationRef: "authorization", DesiredStateRef: "desired"}}}}
	in := uncertainty.Request{Key: k, Gate: app.GateKey{Store: k.Store, Cluster: "physical-parent"}, AttemptID: "attempt"}
	begin(t, f, in.AttemptID)
	advance(t, f, in.AttemptID, attempt.GuardAllow)
	advance(t, f, in.AttemptID, attempt.DispatchCommitted)
	s, err := uncertainty.New(f, f, k.Store)
	must(t, err)
	return f, s, in
}

func begin(t *testing.T, f *fixtureStore, id string) {
	t.Helper()
	e, err := f.snapshot.Effect.BeginAttempt(id)
	must(t, err)
	f.snapshot.Effect = e
}

func advance(t *testing.T, f *fixtureStore, id string, event attempt.Event) {
	t.Helper()
	in := effect.Input{Event: event}
	kind := map[attempt.Event]effect.BasisKind{attempt.GuardAllow: effect.GuardDecisionRecord, attempt.DispatchCommitted: effect.AuthorizedCommandRecord,
		attempt.ResponseReceived: effect.ReceiptRecord, attempt.NoEffectProven: effect.NoEffectProofRecord}[event]
	if kind != "" {
		in.Basis = effect.Basis{Kind: kind, Reference: id + "/" + string(event), Binding: effect.Binding{Identity: f.snapshot.Key.Identity, AttemptID: id}}
	}
	if event == attempt.GuardAllow {
		in.ReservationRef = "reservation/" + id
	}
	e, err := f.snapshot.Effect.Advance(id, in)
	must(t, err)
	f.snapshot.Effect = e
}

func zero(t *testing.T, e effect.Effect) {
	t.Helper()
	if !reflect.DeepEqual(e, effect.Effect{}) {
		t.Fatal("error exposed a result")
	}
}

func TestRecordDerivesOneConditionalTransition(t *testing.T) {
	for _, state := range []app.OperationState{app.OperationActive, app.OperationCancelled, app.OperationSuperseded} {
		t.Run(string(state), func(t *testing.T) {
			f, s, in := fixture(t)
			f.snapshot.Operation.State = state
			// These flags block new work, not classification of possible dispatch.
			f.snapshot.Operation.CancelRequested, f.snapshot.Operation.Superseded = true, true
			before := f.snapshot
			got, err := s.Record(context.Background(), in)
			must(t, err)
			wantCommand := uncertainty.Commit{Key: in.Key, Gate: in.Gate, AttemptID: in.AttemptID,
				ExpectedOperationVersion: 37, ExpectedEffectVersion: 3, ExpectedAttemptVersion: 2}
			if f.reads != 1 || !reflect.DeepEqual(f.calls, []uncertainty.Commit{wantCommand}) {
				t.Fatal("wrong conditional command or call count")
			}
			wantAttempt := before.Effect.Attempts()[0]
			wantAttempt.State, wantAttempt.Version = attempt.Indeterminate, 3
			if got.Identity() != in.Key.Identity || got.Version() != 4 || !reflect.DeepEqual(got.Attempts(), []effect.AttemptSnapshot{wantAttempt}) || !reflect.DeepEqual(before, f.snapshot) {
				t.Fatal("transition changed immutable input or dispatch metadata")
			}
			if _, err := got.BeginAttempt("blind-retry"); !errors.Is(err, effect.ErrRetry) {
				t.Fatal("uncertainty granted retry")
			}
		})
	}
}

func TestRejectsUntrustedReadBeforeWriter(t *testing.T) {
	for _, name := range []string{"store", "scope", "claim", "operation", "effect", "placement", "intent", "read-error"} {
		t.Run(name, func(t *testing.T) {
			f, s, in := fixture(t)
			want := app.ErrSnapshot
			switch name {
			case "store":
				f.snapshot.Key.Store.SchemaVersion++
				want = app.ErrStoreIdentity
			case "scope":
				f.snapshot.Key.Scope.PlacementID = "another"
			case "claim":
				f.snapshot.Key.Epoch++
			case "operation":
				f.snapshot.Operation.ID = "another"
			case "effect":
				e, err := effect.New(effect.Identity{OperationID: "op", EffectID: "another", PlanID: "plan"})
				must(t, err)
				f.snapshot.Effect = e
			case "placement":
				f.snapshot.Placement.Namespace = "another"
			case "intent":
				f.snapshot.Operation.Intent.IntentRevision++
				want = app.ErrIntentMismatch
			case "read-error":
				f.readErr = lost
				want = lost
			}
			got, err := s.Record(context.Background(), in)
			if !errors.Is(err, want) || f.reads != 1 || len(f.calls) != 0 || errors.Is(err, uncertainty.ErrWriteUnconfirmed) {
				t.Fatalf("read refusal lost: %v", err)
			}
			zero(t, got)
		})
	}
}

func TestRejectsUnsupportedHistories(t *testing.T) {
	for _, name := range []string{"missing-id", "empty", "proposed", "reserved", "indeterminate", "verifying", "second-executing", "old-id"} {
		t.Run(name, func(t *testing.T) {
			f, s, in := fixture(t)
			switch name {
			case "missing-id":
				in.AttemptID = "absent"
			case "empty", "proposed", "reserved":
				e, err := effect.New(in.Key.Identity)
				must(t, err)
				f.snapshot.Effect = e
				if name != "empty" {
					begin(t, f, in.AttemptID)
				}
				if name == "reserved" {
					advance(t, f, in.AttemptID, attempt.GuardAllow)
				}
			case "indeterminate":
				advance(t, f, in.AttemptID, attempt.DispatchUncertain)
			case "verifying":
				advance(t, f, in.AttemptID, attempt.ResponseReceived)
			case "second-executing", "old-id":
				advance(t, f, in.AttemptID, attempt.NoEffectProven)
				begin(t, f, "second")
				advance(t, f, "second", attempt.GuardAllow)
				advance(t, f, "second", attempt.DispatchCommitted)
				if name == "second-executing" {
					in.AttemptID = "second"
				}
			}
			got, err := s.Record(context.Background(), in)
			if !errors.Is(err, uncertainty.ErrUnsupported) || f.reads != 1 || len(f.calls) != 0 {
				t.Fatalf("unsupported history reached writer: %v", err)
			}
			zero(t, got)
		})
	}
}

func TestRejectsInactiveOperation(t *testing.T) {
	for _, state := range []app.OperationState{app.OperationAccepted, app.OperationCompleted, app.OperationRejected, "", "unknown"} {
		t.Run(string(state), func(t *testing.T) {
			f, s, in := fixture(t)
			f.snapshot.Operation.State = state
			got, err := s.Record(context.Background(), in)
			if !errors.Is(err, app.ErrOperationInactive) || len(f.calls) != 0 {
				t.Fatalf("inactive operation reached writer: %v", err)
			}
			zero(t, got)
		})
	}
}

func TestCompletionFailureRequiresSeparateRead(t *testing.T) {
	for _, name := range []string{"before-commit", "after-commit", "cancel-after-commit", "stale-cas"} {
		t.Run(name, func(t *testing.T) {
			f, s, in := fixture(t)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			cause := lost
			if name == "cancel-after-commit" {
				cause = context.Canceled
			}
			if name == "stale-cas" {
				cause = app.ErrConflict
				f.afterRead = func() { f.snapshot.Operation.Version++ }
			}
			f.write = func(c uncertainty.Commit) error {
				if name == "stale-cas" {
					if c.ExpectedOperationVersion == f.snapshot.Operation.Version {
						t.Fatal("caller fabricated fresh CAS")
					}
					return app.ErrConflict
				}
				if name != "before-commit" {
					advance(t, f, in.AttemptID, attempt.DispatchUncertain)
				}
				if name == "cancel-after-commit" {
					cancel()
					return nil
				}
				return lost
			}
			got, err := s.Record(ctx, in)
			if !errors.Is(err, uncertainty.ErrWriteUnconfirmed) || !errors.Is(err, cause) || len(f.calls) != 1 || f.reads != 1 {
				t.Fatalf("completion failure retried or confirmed: %v", err)
			}
			zero(t, got)
			q, err := app.NewAttemptQueryService(f, in.Key.Store)
			must(t, err)
			read, err := q.ReadAttempt(context.Background(), in.Key, in.AttemptID)
			must(t, err)
			want := attempt.Executing
			if name == "after-commit" || name == "cancel-after-commit" {
				want = attempt.Indeterminate
			}
			if read.Attempt.State != want || read.Attempt.Dispatch != effect.MayHaveBeenSent {
				t.Fatal("explicit recovery lost uncertainty")
			}
			if _, err := read.Snapshot.Effect.BeginAttempt("blind-retry"); !errors.Is(err, effect.ErrRetry) {
				t.Fatal("recovery permitted retry")
			}
		})
	}
}

func TestInvalidRequestAndCancellationDoNoWrite(t *testing.T) {
	for _, name := range []string{"key-store", "gate-store", "cluster-empty", "cluster-space", "attempt-id", "epoch", "cancel-before", "cancel-after-read"} {
		t.Run(name, func(t *testing.T) {
			f, s, in := fixture(t)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			want, reads := app.ErrRequest, 0
			switch name {
			case "key-store":
				in.Key.Store.SchemaVersion++
				want = app.ErrStoreIdentity
			case "gate-store":
				in.Gate.Store.UUID = "another"
				want = app.ErrStoreIdentity
			case "cluster-empty":
				in.Gate.Cluster = ""
			case "cluster-space":
				in.Gate.Cluster = " parent"
			case "attempt-id":
				in.AttemptID = ""
			case "epoch":
				in.Key.Epoch = 0
			case "cancel-before":
				cancel()
				want = context.Canceled
			case "cancel-after-read":
				f.afterRead = cancel
				want, reads = context.Canceled, 1
			}
			got, err := s.Record(ctx, in)
			if !errors.Is(err, want) || f.reads != reads || len(f.calls) != 0 {
				t.Fatalf("invalid input/cancellation reached writer: %v", err)
			}
			zero(t, got)
		})
	}
}

func TestConfiguration(t *testing.T) {
	f, _, in := fixture(t)
	for _, v := range []struct {
		r   app.AttemptReader
		w   uncertainty.Writer
		pin app.StoreIdentity
	}{
		{nil, f, in.Key.Store}, {f, nil, in.Key.Store}, {f, f, app.StoreIdentity{}},
	} {
		s, err := uncertainty.New(v.r, v.w, v.pin)
		if s != nil || !errors.Is(err, app.ErrConfiguration) {
			t.Fatal("invalid configuration accepted")
		}
	}
	for _, s := range []*uncertainty.Service{nil, {}} {
		got, err := s.Record(context.Background(), in)
		if !errors.Is(err, app.ErrConfiguration) {
			t.Fatal("zero service accepted")
		}
		zero(t, got)
	}
	if f.reads != 0 || len(f.calls) != 0 {
		t.Fatal("configuration performed I/O")
	}
}
