package application_test

import (
	"context"
	"errors"
	"fmt"
	"reflect"
	"sync"
	"testing"
	"time"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// storeFixture models the port's atomic commit contract under a mutex. It has no
// PostgreSQL, authenticated principal or trusted lease clock; leaseLive is an
// explicit test assertion. These tests exercise service calls and arbitration,
// not SQL isolation, persistence, evidence verification or external fencing.
type storeFixture struct {
	mu              sync.Mutex
	snapshot        app.AttemptSnapshot
	leaseLive       bool
	loads           int
	commits         []app.AttemptCommit
	writes          int
	loadError       error
	commitError     error
	commitThenError bool
	afterLoad       func()
	beforeCommit    func(*storeFixture)
}

func (s *storeFixture) LoadAttempt(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {
	s.mu.Lock()
	s.loads++
	snapshot, err, hook := s.snapshot, s.loadError, s.afterLoad
	s.mu.Unlock()
	if hook != nil {
		hook()
	}
	return snapshot, err
}

func (s *storeFixture) CommitAttempt(ctx context.Context, c app.AttemptCommit) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.commits = append(s.commits, c)
	if s.beforeCommit != nil {
		s.beforeCommit(s)
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	if s.commitError != nil && !s.commitThenError {
		return s.commitError
	}
	if c.Key != s.snapshot.Key || !s.leaseLive ||
		c.ExpectedOperationVersion != s.snapshot.Operation.Version || c.ExpectedEffectVersion != s.snapshot.Effect.Version() {
		return app.ErrConflict
	}
	next, err := app.ProposeAttempt(c.Key, s.snapshot, c.AttemptID)
	if err != nil {
		return err
	}
	s.snapshot.Effect = next
	s.writes++
	return s.commitError
}

// fixture creates separately specified accepted intent and plan context so a
// missing context comparison cannot be masked by copying the implementation.
func fixture(t *testing.T) (*storeFixture, *app.AttemptService, app.AttemptKey) {
	t.Helper()
	exact, err := target.New(target.Fields{ClusterIdentity: "registered-cluster", Namespace: "workloads",
		APIVersion: "apps/v1", Kind: "Deployment", Name: "service", Container: "app"})
	if err != nil {
		t.Fatal(err)
	}
	key := app.AttemptKey{Store: app.StoreIdentity{UUID: "expected-store", SchemaVersion: 1, CanonicalizationVersion: 1},
		Scope:    app.Scope{ControlDomainID: "domain-1", PlacementID: "placement-1", CoordinationID: "scope-1"},
		WorkerID: "controller-1", Epoch: 7,
		Identity: effect.Identity{OperationID: "operation-1", EffectID: "effect-1", PlanID: "plan-1"}}
	e, err := effect.New(key.Identity)
	if err != nil {
		t.Fatal(err)
	}
	p, err := plan.NewCreate(plan.Metadata{Identity: key.Identity, Target: exact,
		IntentRef: "intent-1", IntentRevision: 42, PrincipalRef: "principal-1", ClientRequestID: "request-1",
		Transport: plan.DirectMTLS, OwnerRef: "owner-1", ArtifactAuthorizationRef: "authorization-1", DesiredStateRef: "template-1"},
		plan.AbsenceSnapshot{Target: exact, ObservationRef: "absence-1"})
	if err != nil {
		t.Fatal(err)
	}
	store := &storeFixture{leaseLive: true, snapshot: app.AttemptSnapshot{Key: key,
		Placement: app.Placement{ClusterIdentity: "registered-cluster", Namespace: "workloads", Deployment: "service"},
		Operation: app.OperationSnapshot{ID: "operation-1", Version: 12, State: app.OperationActive,
			Intent: app.AcceptedIntent{Target: exact, IntentRef: "intent-1", IntentRevision: 42,
				PrincipalRef: "principal-1", ClientRequestID: "request-1", Transport: plan.DirectMTLS,
				OwnerRef: "owner-1", ArtifactAuthorizationRef: "authorization-1", DesiredStateRef: "template-1"}},
		Plan: p, Effect: e}}
	service, err := app.NewAttemptService(store, key.Store)
	if err != nil {
		t.Fatal(err)
	}
	return store, service, key
}

// history supplies typed metadata assertions only; no test ref is a proof.
func history(t *testing.T, s *storeFixture, events ...attempt.Event) {
	t.Helper()
	e, err := s.snapshot.Effect.BeginAttempt("old-attempt")
	if err != nil {
		t.Fatal(err)
	}
	for _, event := range events {
		kinds := map[attempt.Event]effect.BasisKind{
			attempt.GuardAllow: effect.GuardDecisionRecord, attempt.CancelBeforeDispatch: effect.CancellationRecord,
			attempt.DispatchCommitted: effect.AuthorizedCommandRecord, attempt.NoEffectProven: effect.NoEffectProofRecord,
			attempt.ResponseReceived: effect.ReceiptRecord, attempt.CurrentAbsenceObserved: effect.WitnessAbsenceRecord,
		}
		input := effect.Input{Event: event}
		if kind := kinds[event]; kind != "" {
			input.Basis = effect.Basis{Kind: kind, Reference: "old-" + string(event),
				Binding: effect.Binding{Identity: e.Identity(), AttemptID: "old-attempt"}}
		}
		if event == attempt.GuardAllow {
			input.ReservationRef = "old-reservation"
		}
		e, err = e.Advance("old-attempt", input)
		if err != nil {
			t.Fatal(err)
		}
	}
	s.snapshot.Effect = e
}

func noResult(t *testing.T, got effect.Effect) {
	t.Helper()
	if got.Identity() != (effect.Identity{}) || got.Version() != 0 || len(got.Attempts()) != 0 {
		t.Fatalf("error exposed a usable proposal: %+v", got)
	}
}

func TestActiveOperationCommitsOnlyAnUnreservedProposal(t *testing.T) {
	s, service, key := fixture(t)
	original := s.snapshot
	got, err := service.BeginAttempt(context.Background(), key, "new-attempt")
	if err != nil {
		t.Fatal(err)
	}
	if s.loads != 1 || len(s.commits) != 1 || s.writes != 1 {
		t.Fatalf("proposal was not committed exactly once: loads=%d commits=%d writes=%d", s.loads, len(s.commits), s.writes)
	}
	wantCommit := app.AttemptCommit{Key: key, ExpectedOperationVersion: 12, ExpectedEffectVersion: 0, AttemptID: "new-attempt"}
	if s.commits[0] != wantCommit {
		t.Fatalf("lost conditional commit context: %+v", s.commits[0])
	}
	want := effect.AttemptSnapshot{ID: "new-attempt", Number: 1, State: attempt.Proposed, Dispatch: effect.NotCommitted}
	if got.Identity() != key.Identity || got.Version() != 1 || !reflect.DeepEqual(got.Attempts(), []effect.AttemptSnapshot{want}) ||
		!reflect.DeepEqual(got, s.snapshot.Effect) || s.snapshot.Operation != original.Operation || s.snapshot.Plan != original.Plan ||
		len(original.Effect.Attempts()) != 0 {
		t.Fatalf("proposal gained authority or changed immutable input: %+v", got.Attempts())
	}
}

func TestClosedOperationCannotStartOrRetryAnAttempt(t *testing.T) {
	for _, prior := range []struct {
		name   string
		events []attempt.Event
	}{
		{"first", nil},
		{"cancelled-child", []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch}},
		{"no-effect-child", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven}},
	} {
		for _, state := range []app.OperationState{app.OperationAccepted, app.OperationCompleted, app.OperationRejected,
			app.OperationCancelled, app.OperationSuperseded, "", "unknown"} {
			t.Run(prior.name+"/"+string(state), func(t *testing.T) {
				s, service, key := fixture(t)
				if prior.events != nil {
					history(t, s, prior.events...)
				}
				s.snapshot.Operation.State = state
				before := s.snapshot
				got, err := service.BeginAttempt(context.Background(), key, "new-attempt")
				if !errors.Is(err, app.ErrOperationInactive) || len(s.commits) != 0 || s.writes != 0 {
					t.Fatalf("closed operation admitted new work: state=%s err=%v commits=%d", state, err, len(s.commits))
				}
				noResult(t, got)
				if !reflect.DeepEqual(before, s.snapshot) {
					t.Fatal("rejected proposal changed history")
				}
			})
		}
	}
	for _, flag := range []string{"cancel", "supersede"} {
		t.Run(flag+"-while-active", func(t *testing.T) {
			s, service, key := fixture(t)
			history(t, s, attempt.GuardAllow, attempt.CancelBeforeDispatch)
			s.snapshot.Operation.CancelRequested = flag == "cancel"
			s.snapshot.Operation.Superseded = flag == "supersede"
			got, err := service.BeginAttempt(context.Background(), key, "new-attempt")
			if !errors.Is(err, app.ErrOperationInactive) || len(s.commits) != 0 {
				t.Fatalf("pending cancellation/supersession admitted work: %v", err)
			}
			noResult(t, got)
		})
	}
}

func TestActiveOperationRetainsEffectRetryRestrictions(t *testing.T) {
	for _, prior := range []struct {
		name     string
		events   []attempt.Event
		eligible bool
	}{
		{"cancelled", []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch}, true},
		{"no-effect", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven}, true},
		{"proposed", nil, false},
		{"unknown", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain}, false},
		{"current-absence", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.CurrentAbsenceObserved}, false},
	} {
		t.Run(prior.name, func(t *testing.T) {
			s, service, key := fixture(t)
			history(t, s, prior.events...)
			before := s.snapshot.Effect
			got, err := service.BeginAttempt(context.Background(), key, "new-attempt")
			if !prior.eligible {
				if !errors.Is(err, effect.ErrRetry) || len(s.commits) != 0 {
					t.Fatalf("active operation bypassed effect retry gate: %v", err)
				}
				noResult(t, got)
				return
			}
			if err != nil || s.writes != 1 || len(got.Attempts()) != 2 {
				t.Fatalf("eligible retry refused: %v", err)
			}
			if got.Attempts()[0] != before.Attempts()[0] || s.commits[0].ExpectedEffectVersion != before.Version() ||
				got.Attempts()[1] != (effect.AttemptSnapshot{ID: "new-attempt", Number: 2, State: attempt.Proposed, Dispatch: effect.NotCommitted}) {
				t.Fatal("retry lost history/version or inherited old authority")
			}
		})
	}
}

func TestPlanMustMatchEveryAcceptedIntentField(t *testing.T) {
	changes := []struct {
		name   string
		change func(*app.AcceptedIntent)
	}{
		{"target", func(i *app.AcceptedIntent) {
			fields := i.Target.Fields()
			fields.Container = "other-container"
			var err error
			i.Target, err = target.New(fields)
			if err != nil {
				t.Fatal(err)
			}
		}},
		{"intent-ref", func(i *app.AcceptedIntent) { i.IntentRef = "other-intent" }},
		{"revision", func(i *app.AcceptedIntent) { i.IntentRevision++ }},
		{"principal", func(i *app.AcceptedIntent) { i.PrincipalRef = "other-principal" }},
		{"request", func(i *app.AcceptedIntent) { i.ClientRequestID = "other-request" }},
		{"transport", func(i *app.AcceptedIntent) { i.Transport = plan.TorOnionMTLS }},
		{"owner", func(i *app.AcceptedIntent) { i.OwnerRef = "other-owner" }},
		{"authorization", func(i *app.AcceptedIntent) { i.ArtifactAuthorizationRef = "other-authorization" }},
		{"template", func(i *app.AcceptedIntent) { i.DesiredStateRef = "other-template" }},
	}
	for _, change := range changes {
		t.Run(change.name, func(t *testing.T) {
			s, service, key := fixture(t)
			change.change(&s.snapshot.Operation.Intent)
			got, err := service.BeginAttempt(context.Background(), key, "new-attempt")
			if !errors.Is(err, app.ErrIntentMismatch) || len(s.commits) != 0 {
				t.Fatalf("foreign accepted context admitted work: %s: %v", change.name, err)
			}
			noResult(t, got)
		})
	}
}

func TestForeignSnapshotNeverReachesCommit(t *testing.T) {
	changes := []struct {
		name   string
		change func(*app.AttemptSnapshot)
		want   error
	}{
		{"store-uuid", func(s *app.AttemptSnapshot) { s.Key.Store.UUID = "other-store" }, app.ErrStoreIdentity},
		{"schema", func(s *app.AttemptSnapshot) { s.Key.Store.SchemaVersion++ }, app.ErrStoreIdentity},
		{"canonicalization", func(s *app.AttemptSnapshot) { s.Key.Store.CanonicalizationVersion++ }, app.ErrStoreIdentity},
		{"domain", func(s *app.AttemptSnapshot) { s.Key.Scope.ControlDomainID = "other-domain" }, app.ErrSnapshot},
		{"scope", func(s *app.AttemptSnapshot) { s.Key.Scope.CoordinationID = "other-scope" }, app.ErrSnapshot},
		{"placement-key", func(s *app.AttemptSnapshot) { s.Key.Scope.PlacementID = "other-placement" }, app.ErrSnapshot},
		{"worker", func(s *app.AttemptSnapshot) { s.Key.WorkerID = "other-worker" }, app.ErrSnapshot},
		{"epoch", func(s *app.AttemptSnapshot) { s.Key.Epoch++ }, app.ErrSnapshot},
		{"operation-key", func(s *app.AttemptSnapshot) { s.Key.Identity.OperationID = "other-operation" }, app.ErrSnapshot},
		{"effect-key", func(s *app.AttemptSnapshot) { s.Key.Identity.EffectID = "other-effect" }, app.ErrSnapshot},
		{"plan-key", func(s *app.AttemptSnapshot) { s.Key.Identity.PlanID = "other-plan" }, app.ErrSnapshot},
		{"operation-row", func(s *app.AttemptSnapshot) { s.Operation.ID = "other-operation" }, app.ErrSnapshot},
		{"negative-version", func(s *app.AttemptSnapshot) { s.Operation.Version = -1 }, app.ErrSnapshot},
		{"empty-effect", func(s *app.AttemptSnapshot) { s.Effect = effect.Effect{} }, app.ErrSnapshot},
		{"coherent-foreign-effect", func(s *app.AttemptSnapshot) {
			m := s.Plan.Metadata()
			m.Identity.EffectID = "other-effect"
			var err error
			s.Effect, err = effect.New(m.Identity)
			if err != nil {
				t.Fatal(err)
			}
			s.Plan, err = plan.NewCreate(m, plan.AbsenceSnapshot{Target: m.Target, ObservationRef: "absence-2"})
			if err != nil {
				t.Fatal(err)
			}
		}, app.ErrSnapshot},
		{"empty-plan", func(s *app.AttemptSnapshot) { s.Plan = plan.ActionPlan{} }, plan.ErrMetadata},
		{"foreign-plan", func(s *app.AttemptSnapshot) {
			m := s.Plan.Metadata()
			m.Identity.PlanID = "other-plan"
			var err error
			s.Plan, err = plan.NewCreate(m, plan.AbsenceSnapshot{Target: m.Target, ObservationRef: "absence-2"})
			if err != nil {
				t.Fatal(err)
			}
		}, plan.ErrEffect},
		{"placement-cluster", func(s *app.AttemptSnapshot) { s.Placement.ClusterIdentity = "other-cluster" }, app.ErrSnapshot},
		{"placement-namespace", func(s *app.AttemptSnapshot) { s.Placement.Namespace = "other-namespace" }, app.ErrSnapshot},
		{"placement-name", func(s *app.AttemptSnapshot) { s.Placement.Deployment = "other-deployment" }, app.ErrSnapshot},
	}
	for _, change := range changes {
		t.Run(change.name, func(t *testing.T) {
			s, service, key := fixture(t)
			change.change(&s.snapshot)
			got, err := service.BeginAttempt(context.Background(), key, "new-attempt")
			if !errors.Is(err, change.want) || len(s.commits) != 0 || s.writes != 0 {
				t.Fatalf("foreign snapshot admitted work: %s: %v", change.name, err)
			}
			noResult(t, got)
		})
	}
}

func TestConcurrentProposalsHaveOneConditionalWinner(t *testing.T) {
	s, service, key := fixture(t)
	ready, release := make(chan struct{}, 2), make(chan struct{})
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	s.afterLoad = func() {
		ready <- struct{}{}
		select {
		case <-release:
		case <-ctx.Done():
		}
	}
	errs := make(chan error, 2)
	for _, id := range []string{"proposal-a", "proposal-b"} {
		go func() { _, err := service.BeginAttempt(ctx, key, id); errs <- err }()
	}
	for range 2 {
		select {
		case <-ready:
		case <-ctx.Done():
			t.Fatal("proposals did not both load the same version")
		}
	}
	close(release)
	winners, conflicts := 0, 0
	for range 2 {
		err := <-errs
		if err == nil {
			winners++
		} else if errors.Is(err, app.ErrConflict) {
			conflicts++
		} else {
			t.Fatal(err)
		}
	}
	if winners != 1 || conflicts != 1 || s.writes != 1 || len(s.snapshot.Effect.Attempts()) != 1 ||
		s.loads != 2 || len(s.commits) != 2 {
		t.Fatalf("concurrent proposals bypassed conditional commit: winners=%d conflicts=%d writes=%d", winners, conflicts, s.writes)
	}
}

func TestChangesAfterLoadFailAtConditionalCommit(t *testing.T) {
	for _, change := range []struct {
		name   string
		change func(*storeFixture)
	}{
		{"cancel", func(s *storeFixture) { s.snapshot.Operation.CancelRequested = true; s.snapshot.Operation.Version++ }},
		{"supersede", func(s *storeFixture) { s.snapshot.Operation.Superseded = true; s.snapshot.Operation.Version++ }},
		{"complete", func(s *storeFixture) {
			s.snapshot.Operation.State = app.OperationCompleted
			s.snapshot.Operation.Version++
		}},
		{"authorization-rejected", func(s *storeFixture) {
			s.snapshot.Operation.State = app.OperationRejected
			s.snapshot.Operation.Version++
		}},
		{"epoch", func(s *storeFixture) { s.snapshot.Key.Epoch++ }},
		{"expired-lease", func(s *storeFixture) { s.leaseLive = false }},
		{"restore-store", func(s *storeFixture) { s.snapshot.Key.Store.UUID = "restored-store" }},
	} {
		t.Run(change.name, func(t *testing.T) {
			s, service, key := fixture(t)
			s.beforeCommit = change.change
			got, err := service.BeginAttempt(context.Background(), key, "new-attempt")
			if !errors.Is(err, app.ErrConflict) || s.writes != 0 || s.loads != 1 || len(s.commits) != 1 {
				t.Fatalf("stale proposal committed or silently retried: %s: %v", change.name, err)
			}
			noResult(t, got)
		})
	}
}

func TestPortErrorsAndCancellationNeverExposeAProposal(t *testing.T) {
	failure := errors.New("unavailable or unconfirmed store response")
	for _, where := range []string{"load", "commit", "commit-response-lost", "cancel-before-load", "cancel-after-load"} {
		t.Run(where, func(t *testing.T) {
			s, service, key := fixture(t)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			want := failure
			switch where {
			case "load":
				s.loadError = failure
			case "commit":
				s.commitError = failure
			case "commit-response-lost":
				s.commitError, s.commitThenError = failure, true
			case "cancel-before-load":
				cancel()
				want = context.Canceled
			case "cancel-after-load":
				s.afterLoad = cancel
				want = context.Canceled
			}
			got, err := service.BeginAttempt(ctx, key, "new-attempt")
			if !errors.Is(err, want) || s.loads > 1 || len(s.commits) > 1 {
				t.Fatalf("error hidden or automatically retried: %s: %v", where, err)
			}
			noResult(t, got)
			wantWrites, wantLoads, wantCommits := 0, 1, 0
			if where == "commit-response-lost" {
				wantWrites = 1
			}
			if where == "commit" || where == "commit-response-lost" {
				wantCommits = 1
			}
			if where == "cancel-before-load" {
				wantLoads = 0
			}
			if s.writes != wantWrites || s.loads != wantLoads || len(s.commits) != wantCommits {
				t.Fatalf("unexpected port effects after error: loads=%d commits=%d writes=%d", s.loads, len(s.commits), s.writes)
			}
		})
	}
}

func TestInvalidConfigurationAndRequestsDoNotTouchStore(t *testing.T) {
	s, service, key := fixture(t)
	for _, expected := range []app.StoreIdentity{{}, {UUID: " store", SchemaVersion: 1, CanonicalizationVersion: 1},
		{UUID: "store", SchemaVersion: 0, CanonicalizationVersion: 1}, {UUID: "store", SchemaVersion: 1, CanonicalizationVersion: -1}} {
		if got, err := app.NewAttemptService(s, expected); !errors.Is(err, app.ErrConfiguration) || got != nil {
			t.Fatalf("invalid configuration accepted: %v", err)
		}
	}
	if _, err := app.NewAttemptService(nil, key.Store); !errors.Is(err, app.ErrConfiguration) {
		t.Fatal(err)
	}
	for _, invalid := range []*app.AttemptService{nil, {}} {
		got, err := invalid.BeginAttempt(context.Background(), key, "new-attempt")
		if !errors.Is(err, app.ErrConfiguration) {
			t.Fatal(err)
		}
		noResult(t, got)
	}
	for _, bad := range []string{"", " ", " id", "id\n"} {
		got, err := service.BeginAttempt(context.Background(), key, bad)
		if !errors.Is(err, app.ErrRequest) {
			t.Fatalf("invalid attempt ID accepted: %v", err)
		}
		noResult(t, got)
	}
	for index, change := range []func(*app.AttemptKey){
		func(k *app.AttemptKey) { k.Store.UUID = "other-store" },
		func(k *app.AttemptKey) { k.Scope.ControlDomainID = "" },
		func(k *app.AttemptKey) { k.Scope.PlacementID = " " },
		func(k *app.AttemptKey) { k.Scope.CoordinationID = " scope" },
		func(k *app.AttemptKey) { k.WorkerID = "" },
		func(k *app.AttemptKey) { k.Epoch = 0 },
		func(k *app.AttemptKey) { k.Identity.EffectID = "" },
	} {
		t.Run(fmt.Sprint(index), func(t *testing.T) {
			invalid := key
			change(&invalid)
			got, err := service.BeginAttempt(context.Background(), invalid, "new-attempt")
			want := app.ErrRequest
			if index == 0 {
				want = app.ErrStoreIdentity
			}
			if !errors.Is(err, want) {
				t.Fatalf("invalid work key accepted: %v", err)
			}
			noResult(t, got)
		})
	}
	if s.loads != 0 || len(s.commits) != 0 {
		t.Fatal("invalid request touched store")
	}
}
