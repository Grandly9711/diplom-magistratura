package application_test

import (
	"context"
	"errors"
	"reflect"
	"testing"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// queryReader deliberately exposes only load; the service under test cannot
// reach storeFixture.CommitAttempt through its consumer-owned port.
type queryReader struct {
	load func(context.Context, app.AttemptKey) (app.AttemptSnapshot, error)
}

func (r queryReader) LoadAttempt(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {
	return r.load(ctx, key)
}

func queryFixture(t *testing.T, s *storeFixture, key app.AttemptKey) *app.AttemptQueryService {
	t.Helper()
	query, err := app.NewAttemptQueryService(queryReader{load: s.LoadAttempt}, key.Store)
	if err != nil {
		t.Fatal(err)
	}
	return query
}

func noQueryResult(t *testing.T, got app.AttemptReadResult) {
	t.Helper()
	if !reflect.DeepEqual(app.AttemptReadResult{}, got) {
		t.Fatal("query error exposed a usable observation")
	}
}

// TestAttemptQueryRecoversTheStoredProposalWithoutWriting distinguishes identical
// commit errors by the next successful store read, without changing records.
func TestAttemptQueryRecoversTheStoredProposalWithoutWriting(t *testing.T) {
	for _, applied := range []bool{false, true} {
		name := "unapplied"
		if applied {
			name = "response-lost"
		}
		t.Run(name, func(t *testing.T) {
			s, proposer, key := fixture(t)
			failure := errors.New("unconfirmed proposal commit")
			s.commitError, s.commitThenError = failure, applied
			got, err := proposer.BeginAttempt(context.Background(), key, "uncertain-proposal")
			if !errors.Is(err, failure) {
				t.Fatalf("proposal did not surface ambiguous error: %v", err)
			}
			noResult(t, got)
			before, commits, writes := s.snapshot, len(s.commits), s.writes
			query := queryFixture(t, s, key)
			observed, err := query.ReadAttempt(context.Background(), key, "uncertain-proposal")
			want := app.AttemptReadResult{Snapshot: before, AttemptID: "uncertain-proposal", Presence: app.AttemptNotRecorded}
			if applied {
				want.Presence = app.AttemptRecorded
				want.Attempt = effect.AttemptSnapshot{ID: "uncertain-proposal", Number: 1, State: attempt.Proposed, Dispatch: effect.NotCommitted}
			}
			if err != nil || !reflect.DeepEqual(want, observed) {
				t.Fatalf("query did not report actual scoped commit outcome: %v", err)
			}
			if s.loads != 2 || len(s.commits) != commits || s.writes != writes || !reflect.DeepEqual(before, s.snapshot) {
				t.Fatal("recovery query wrote or repeated a port call")
			}
		})
	}
}

// TestAttemptQueryReadsClosedOperationsAndHistoricalIDs prevents recovery from
// reopening an Operation or substituting its latest Attempt for the requested ID.
func TestAttemptQueryReadsClosedOperationsAndHistoricalIDs(t *testing.T) {
	for _, state := range []app.OperationState{app.OperationAccepted, app.OperationActive, app.OperationCompleted,
		app.OperationRejected, app.OperationCancelled, app.OperationSuperseded, "unknown"} {
		t.Run(string(state), func(t *testing.T) {
			s, _, key := fixture(t)
			history(t, s, attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven)
			var err error
			s.snapshot.Effect, err = s.snapshot.Effect.BeginAttempt("latest-proposal")
			if err != nil {
				t.Fatal(err)
			}
			s.snapshot.Operation.State = state
			s.snapshot.Operation.CancelRequested, s.snapshot.Operation.Superseded = true, true
			before := s.snapshot
			query := queryFixture(t, s, key)
			for index, id := range []string{"old-attempt", "latest-proposal"} {
				got, err := query.ReadAttempt(context.Background(), key, id)
				if err != nil || got.Presence != app.AttemptRecorded || got.AttemptID != id ||
					got.Attempt != before.Effect.Attempts()[index] || !reflect.DeepEqual(before, got.Snapshot) {
					t.Fatalf("query hid closed operation or substituted latest attempt: %s: %v", id, err)
				}
			}
			if s.loads != 2 || len(s.commits) != 0 || s.writes != 0 || !reflect.DeepEqual(before, s.snapshot) {
				t.Fatal("historical read mutated or retried closed work")
			}
		})
	}
}

// TestAttemptQueryMissingIDDoesNotEraseUnknownHistory verifies that missing local
// metadata cannot turn another possibly dispatched Attempt into NO_EFFECT.
func TestAttemptQueryMissingIDDoesNotEraseUnknownHistory(t *testing.T) {
	s, proposer, key := fixture(t)
	history(t, s, attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain)
	before := s.snapshot
	query := queryFixture(t, s, key)
	got, err := query.ReadAttempt(context.Background(), key, "not-recorded")
	want := app.AttemptReadResult{Snapshot: before, AttemptID: "not-recorded", Presence: app.AttemptNotRecorded}
	if err != nil || !reflect.DeepEqual(want, got) || s.loads != 1 || len(s.commits) != 0 {
		t.Fatalf("missing ID was converted into an effect outcome or new work: %v", err)
	}
	proposal, err := proposer.BeginAttempt(context.Background(), key, "not-recorded")
	if !errors.Is(err, effect.ErrRetry) || len(s.commits) != 0 || !reflect.DeepEqual(before, s.snapshot) {
		t.Fatalf("missing-ID observation enabled blind retry of UNKNOWN: %v", err)
	}
	noResult(t, proposal)
	got, err = query.ReadAttempt(context.Background(), key, "old-attempt")
	if err != nil || got.Attempt.State != attempt.Indeterminate || got.Attempt.Dispatch != effect.MayHaveBeenSent {
		t.Fatalf("query lost the existing UNKNOWN marker: %v", err)
	}
}

// TestAttemptQueryRejectsForeignSnapshots checks exact store/scope/identity and
// Placement; valid but foreign metadata must never become a read observation.
func TestAttemptQueryRejectsForeignSnapshots(t *testing.T) {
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
		{"placement", func(s *app.AttemptSnapshot) { s.Key.Scope.PlacementID = "other-placement" }, app.ErrSnapshot},
		{"worker", func(s *app.AttemptSnapshot) { s.Key.WorkerID = "other-worker" }, app.ErrSnapshot},
		{"epoch", func(s *app.AttemptSnapshot) { s.Key.Epoch++ }, app.ErrSnapshot},
		{"operation-key", func(s *app.AttemptSnapshot) { s.Key.Identity.OperationID = "other-operation" }, app.ErrSnapshot},
		{"effect-key", func(s *app.AttemptSnapshot) { s.Key.Identity.EffectID = "other-effect" }, app.ErrSnapshot},
		{"plan-key", func(s *app.AttemptSnapshot) { s.Key.Identity.PlanID = "other-plan" }, app.ErrSnapshot},
		{"operation-link", func(s *app.AttemptSnapshot) { s.Operation.ID = "other-operation" }, app.ErrSnapshot},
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
			s.Plan, err = plan.NewCreate(m, plan.AbsenceSnapshot{Target: m.Target, ObservationRef: "other-absence"})
			if err != nil {
				t.Fatal(err)
			}
		}, app.ErrSnapshot},
		{"empty-plan", func(s *app.AttemptSnapshot) { s.Plan = plan.ActionPlan{} }, plan.ErrMetadata},
		{"plan-link", func(s *app.AttemptSnapshot) {
			m := s.Plan.Metadata()
			m.Identity.PlanID = "other-plan"
			var err error
			s.Plan, err = plan.NewCreate(m, plan.AbsenceSnapshot{Target: m.Target, ObservationRef: "other-absence"})
			if err != nil {
				t.Fatal(err)
			}
		}, plan.ErrEffect},
		{"placement-cluster", func(s *app.AttemptSnapshot) { s.Placement.ClusterIdentity = "other-cluster" }, app.ErrSnapshot},
		{"placement-namespace", func(s *app.AttemptSnapshot) { s.Placement.Namespace = "other-namespace" }, app.ErrSnapshot},
		{"placement-deployment", func(s *app.AttemptSnapshot) { s.Placement.Deployment = "other-deployment" }, app.ErrSnapshot},
	}
	for _, change := range changes {
		t.Run(change.name, func(t *testing.T) {
			s, _, key := fixture(t)
			query := queryFixture(t, s, key)
			change.change(&s.snapshot)
			before := s.snapshot
			got, err := query.ReadAttempt(context.Background(), key, "not-recorded")
			if !errors.Is(err, change.want) || s.loads != 1 || len(s.commits) != 0 || !reflect.DeepEqual(before, s.snapshot) {
				t.Fatalf("query exposed foreign snapshot: %s: %v", change.name, err)
			}
			noQueryResult(t, got)
		})
	}
}

// TestAttemptQueryForwardsTheExactKeyAndContext checks the adapter's scope and
// cancellation inputs, independently of the detached snapshot it returns.
func TestAttemptQueryForwardsTheExactKeyAndContext(t *testing.T) {
	s, _, key := fixture(t)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	loads := 0
	reader := queryReader{load: func(gotContext context.Context, gotKey app.AttemptKey) (app.AttemptSnapshot, error) {
		loads++
		if gotContext != ctx || gotKey != key {
			t.Fatal("query changed the read scope or cancellation context")
		}
		return s.snapshot, nil
	}}
	query, err := app.NewAttemptQueryService(reader, key.Store)
	if err != nil {
		t.Fatal(err)
	}
	got, err := query.ReadAttempt(ctx, key, "not-recorded")
	if err != nil || got.Presence != app.AttemptNotRecorded || loads != 1 {
		t.Fatalf("query did not perform one exact scoped read: %v", err)
	}
}

// TestAttemptQueryMatchesAcceptedContext checks each immutable request field
// independently of Plan identity and versions, using well-formed foreign values.
func TestAttemptQueryMatchesAcceptedContext(t *testing.T) {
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
		{"client-request", func(i *app.AcceptedIntent) { i.ClientRequestID = "other-request" }},
		{"transport", func(i *app.AcceptedIntent) { i.Transport = plan.TorOnionMTLS }},
		{"owner", func(i *app.AcceptedIntent) { i.OwnerRef = "other-owner" }},
		{"authorization", func(i *app.AcceptedIntent) { i.ArtifactAuthorizationRef = "other-authorization" }},
		{"desired-state", func(i *app.AcceptedIntent) { i.DesiredStateRef = "other-template" }},
	}
	for _, change := range changes {
		t.Run(change.name, func(t *testing.T) {
			s, _, key := fixture(t)
			change.change(&s.snapshot.Operation.Intent)
			before := s.snapshot
			got, err := queryFixture(t, s, key).ReadAttempt(context.Background(), key, "not-recorded")
			if !errors.Is(err, app.ErrIntentMismatch) || s.loads != 1 || len(s.commits) != 0 || !reflect.DeepEqual(before, s.snapshot) {
				t.Fatalf("query exposed mismatched accepted context: %s: %v", change.name, err)
			}
			noQueryResult(t, got)
		})
	}
}

// TestAttemptQueryErrorsNeverBecomeAbsence observes load/cancellation errors as
// errors, with no result, no automatic repeat and no missing-ID classification.
func TestAttemptQueryErrorsNeverBecomeAbsence(t *testing.T) {
	for _, where := range []string{"load", "missing-effect", "cancel-before-load", "cancel-after-load"} {
		t.Run(where, func(t *testing.T) {
			s, _, key := fixture(t)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			failure := errors.New("query unavailable")
			want, loads := failure, 1
			switch where {
			case "load":
				s.loadError = failure
			case "missing-effect":
				s.loadError, want = app.ErrSnapshot, app.ErrSnapshot
			case "cancel-before-load":
				cancel()
				want, loads = context.Canceled, 0
			case "cancel-after-load":
				s.afterLoad, want = cancel, context.Canceled
			}
			before := s.snapshot
			got, err := queryFixture(t, s, key).ReadAttempt(ctx, key, "not-recorded")
			if !errors.Is(err, want) || s.loads != loads || len(s.commits) != 0 || !reflect.DeepEqual(before, s.snapshot) {
				t.Fatalf("query error became absence or automatically retried: %s: %v", where, err)
			}
			noQueryResult(t, got)
		})
	}
}

// TestAttemptQueryInvalidRequestsDoNotLoad checks configuration and pinned store
// before reading; rejected requests must not reach even a read-only adapter.
func TestAttemptQueryInvalidRequestsDoNotLoad(t *testing.T) {
	s, _, key := fixture(t)
	reader := queryReader{load: s.LoadAttempt}
	if q, err := app.NewAttemptQueryService(nil, key.Store); !errors.Is(err, app.ErrConfiguration) || q != nil {
		t.Fatal("query accepted missing read port")
	}
	badStore := key.Store
	badStore.UUID = ""
	if q, err := app.NewAttemptQueryService(reader, badStore); !errors.Is(err, app.ErrConfiguration) || q != nil {
		t.Fatal("query accepted invalid pinned store")
	}
	for _, q := range []*app.AttemptQueryService{nil, {}} {
		got, err := q.ReadAttempt(context.Background(), key, "id")
		if !errors.Is(err, app.ErrConfiguration) {
			t.Fatalf("unconfigured query used reader: %v", err)
		}
		noQueryResult(t, got)
	}
	query := queryFixture(t, s, key)
	for _, id := range []string{"", " padded", "padded "} {
		got, err := query.ReadAttempt(context.Background(), key, id)
		if !errors.Is(err, app.ErrRequest) {
			t.Fatalf("query accepted malformed attempt ID: %v", err)
		}
		noQueryResult(t, got)
	}
	wrong := key
	wrong.Store.UUID = "other-store"
	got, err := query.ReadAttempt(context.Background(), wrong, "id")
	if !errors.Is(err, app.ErrStoreIdentity) {
		t.Fatalf("query accepted foreign pinned store: %v", err)
	}
	noQueryResult(t, got)
	wrong = key
	wrong.Epoch = 0
	got, err = query.ReadAttempt(context.Background(), wrong, "id")
	if !errors.Is(err, app.ErrRequest) {
		t.Fatalf("query accepted invalid scoped request: %v", err)
	}
	noQueryResult(t, got)
	if s.loads != 0 || len(s.commits) != 0 {
		t.Fatal("invalid query request touched reader")
	}
}

// TestAttemptQueryLoadsAfreshAndReturnsDetachedValues prevents a prior result
// from hiding changed scope/claim metadata or permitting caller edits to history.
func TestAttemptQueryLoadsAfreshAndReturnsDetachedValues(t *testing.T) {
	s, _, key := fixture(t)
	history(t, s, attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven)
	before := s.snapshot
	query := queryFixture(t, s, key)
	got, err := query.ReadAttempt(context.Background(), key, "old-attempt")
	if err != nil {
		t.Fatal(err)
	}
	got.Attempt.ID = "caller-edit"
	got.Snapshot.Operation.Intent.PrincipalRef = "caller-edit"
	got.Snapshot.Effect.Attempts()[0].ID = "caller-edit"
	if !reflect.DeepEqual(before, s.snapshot) {
		t.Fatal("query result alias changed backing records")
	}
	s.snapshot.Key.Epoch++
	got, err = query.ReadAttempt(context.Background(), key, "old-attempt")
	if !errors.Is(err, app.ErrSnapshot) || s.loads != 2 || len(s.commits) != 0 {
		t.Fatalf("query reused cached observation after claim changed: %v", err)
	}
	noQueryResult(t, got)
	got, err = query.ReadAttempt(context.Background(), s.snapshot.Key, "old-attempt")
	if err != nil || !reflect.DeepEqual(s.snapshot, got.Snapshot) || s.loads != 3 {
		t.Fatalf("query could not read using current scoped key: %v", err)
	}
}
