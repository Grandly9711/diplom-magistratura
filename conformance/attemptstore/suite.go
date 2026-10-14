package attemptstore

import (
	"context"
	"errors"
	"fmt"
	"reflect"
	"testing"
	"time"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// Fixture separates the runtime store port from privileged test setup/inspection.
// A future DB factory supplies these hooks using separate fixture credentials,
// seeds the requested immutable records, and registers its own cleanup with t.
// Inspect must read full persisted Operation/Plan/Effect history even after the
// original worker loses its claim; it must not echo a cached application proposal.
// SetOperation changes only the projection/version specified by a scenario,
// including accepted-context mismatches used to test commit-time revalidation.
// SetPlacement changes only the scoped placement projection, leaving Plan and
// Operation/Effect versions intact for the commit-time mismatch cases. It is a
// privileged fault fixture, not permission to reassign a runtime placement.
// ReplaceClaim installs a fresh live worker/epoch using the store's lease protocol.
// ExpireClaim makes the current lease expired under the store's own clock, without
// changing the key's epoch. These hooks grant no runtime service authority and
// assert no crypto evidence. Any setup or inspection error fails the test.
type Fixture struct {
	Store        app.AttemptStore
	Inspect      func(context.Context, app.AttemptKey) (app.AttemptSnapshot, error)
	SetOperation func(context.Context, app.AttemptKey, app.OperationSnapshot) error
	SetPlacement func(context.Context, app.AttemptKey, app.Placement) error
	ReplaceClaim func(context.Context, app.AttemptKey, string, int64) error
	ExpireClaim  func(context.Context, app.AttemptKey) error
}

// Factory creates an isolated adapter fixture from the given consistent value
// records. Each subtest calls it afresh; implementations must not reset or reuse
// a working database. Record refs are synthetic assertions requiring fixture
// backing records, not verified signatures. Version 1 is a fixture value only.
// The factory may translate projections to its schema; cleanup is its responsibility.
type Factory func(*testing.T, []app.AttemptSnapshot) Fixture

// Run applies the AttemptStore proposal contract directly to an adapter. It
// tests success, closed Operations, accepted-context changes, stale CAS,
// scope/store/claim mismatch, expired lease, retry restrictions, missing rows,
// store-wide AttemptID uniqueness, concurrent proposals and two independent
// scopes. Known gate rejections must leave the inspected records unchanged;
// transport/commit-response loss remains ambiguous and is outside these cases.
// The suite does not test audit/budget tables, DB roles, crash/restore durability, marker I/O
// or the correctness of proof records; those need additional adapter-specific tests.
func Run(t *testing.T, factory Factory) {
	t.Helper()
	if factory == nil {
		t.Fatal("attemptstore: fixture factory required")
	}
	t.Run("commit-preserves-records", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		commitAndCheck(t, ctx, f, s, "new-attempt")
	})
	t.Run("placement-at-commit", func(t *testing.T) {
		for _, change := range []struct {
			name   string
			change func(*app.Placement)
		}{
			{"cluster", func(p *app.Placement) { p.ClusterIdentity = "another-cluster" }},
			{"namespace", func(p *app.Placement) { p.Namespace = "another-namespace" }},
			{"deployment", func(p *app.Placement) { p.Deployment = "another-deployment" }},
		} {
			t.Run(change.name, func(t *testing.T) {
				s, neighbor := seed(t, 1), seed(t, 2)
				f, ctx := open(t, factory, s, neighbor)
				want := s
				change.change(&want.Placement)
				mustSetup(t, f.SetPlacement(ctx, s.Key, want.Placement))
				current := inspect(t, ctx, f, s.Key)
				if !reflect.DeepEqual(want, current) {
					t.Fatal("placement fixture changed versions or immutable context")
				}
				// Fresh CAS tokens leave only the Placement/Plan mismatch to refuse.
				rejected(t, ctx, f, s.Key, command(current, "new-attempt"), nil, "placement")
				if !reflect.DeepEqual(neighbor, inspect(t, ctx, f, neighbor.Key)) {
					t.Fatal("placement fault or rejected commit changed the neighboring scope")
				}
			})
		}
	})
	t.Run("retry-preserves-history", func(t *testing.T) {
		s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.CancelBeforeDispatch)
		f, ctx := open(t, factory, s)
		commitAndCheck(t, ctx, f, s, "new-attempt")
	})
	t.Run("no-effect-retry-preserves-dispatch-history", func(t *testing.T) {
		s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.DispatchCommitted,
			attempt.DispatchUncertain, attempt.ReconciliationStarted, attempt.NoEffectProven)
		f, ctx := open(t, factory, s)
		commitAndCheck(t, ctx, f, s, "new-attempt")
	})
	t.Run("update-plan-preserves-uid-rv", func(t *testing.T) {
		s := seed(t, 1)
		m := s.Plan.Metadata()
		var err error
		s.Plan, err = plan.NewUpdate(m, plan.ResourceSnapshot{Target: m.Target, ObservationRef: "owned-read",
			UID: "deployment-uid", ResourceVersion: "opaque:rv:007", OwnerRef: m.OwnerRef},
			plan.BindingSnapshot{Target: m.Target, BindingRef: "active-binding", UID: "deployment-uid", OwnerRef: m.OwnerRef})
		mustSetup(t, err)
		f, ctx := open(t, factory, s)
		commitAndCheck(t, ctx, f, s, "new-attempt")
	})
	t.Run("operation-gates-at-commit", func(t *testing.T) {
		for _, state := range []app.OperationState{app.OperationAccepted, app.OperationCompleted, app.OperationRejected,
			app.OperationCancelled, app.OperationSuperseded, "", "unknown"} {
			t.Run(string(state), func(t *testing.T) {
				s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.CancelBeforeDispatch)
				f, ctx := open(t, factory, s)
				op := s.Operation
				op.State, op.Version = state, op.Version+1
				mustSetup(t, f.SetOperation(ctx, s.Key, op))
				rejected(t, ctx, f, s.Key, command(inspect(t, ctx, f, s.Key), "new-attempt"), nil, "closed operation")
			})
		}
		for _, flag := range []string{"cancel-requested", "supersede-requested"} {
			t.Run(flag, func(t *testing.T) {
				s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.CancelBeforeDispatch)
				f, ctx := open(t, factory, s)
				op := s.Operation
				op.Version++
				op.CancelRequested, op.Superseded = flag == "cancel-requested", flag == "supersede-requested"
				mustSetup(t, f.SetOperation(ctx, s.Key, op))
				rejected(t, ctx, f, s.Key, command(inspect(t, ctx, f, s.Key), "new-attempt"), nil, "pending cancellation or supersession")
			})
		}
	})
	t.Run("accepted-context-at-commit", func(t *testing.T) {
		changes := []struct {
			name   string
			change func(*app.AcceptedIntent)
		}{
			{"target-cluster", func(i *app.AcceptedIntent) {
				fields := i.Target.Fields()
				fields.ClusterIdentity = "another-cluster"
				i.Target = exactTarget(t, fields)
			}},
			{"target-namespace", func(i *app.AcceptedIntent) {
				fields := i.Target.Fields()
				fields.Namespace = "another-namespace"
				i.Target = exactTarget(t, fields)
			}},
			{"target-deployment", func(i *app.AcceptedIntent) {
				fields := i.Target.Fields()
				fields.Name = "another-deployment"
				i.Target = exactTarget(t, fields)
			}},
			{"target-container", func(i *app.AcceptedIntent) {
				fields := i.Target.Fields()
				fields.Container = "another-container"
				i.Target = exactTarget(t, fields)
			}},
			{"intent-ref", func(i *app.AcceptedIntent) { i.IntentRef = "another-intent" }},
			{"intent-revision", func(i *app.AcceptedIntent) { i.IntentRevision++ }},
			{"principal", func(i *app.AcceptedIntent) { i.PrincipalRef = "another-principal" }},
			{"client-request", func(i *app.AcceptedIntent) { i.ClientRequestID = "another-request" }},
			{"transport", func(i *app.AcceptedIntent) { i.Transport = plan.TorOnionMTLS }},
			{"owner", func(i *app.AcceptedIntent) { i.OwnerRef = "another-owner" }},
			{"authorization", func(i *app.AcceptedIntent) { i.ArtifactAuthorizationRef = "another-authorization" }},
			{"desired-state", func(i *app.AcceptedIntent) { i.DesiredStateRef = "another-template" }},
		}
		for _, change := range changes {
			t.Run(change.name, func(t *testing.T) {
				s := seed(t, 1)
				f, ctx := open(t, factory, s)
				op := s.Operation
				op.Version++
				change.change(&op.Intent)
				mustSetup(t, f.SetOperation(ctx, s.Key, op))
				// Fresh CAS tokens isolate context checking from a stale-version refusal.
				current := inspect(t, ctx, f, s.Key)
				rejected(t, ctx, f, s.Key, command(current, "new-attempt"), nil, "accepted context")
			})
		}
	})
	t.Run("operation-cas", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		stale := command(s, "new-attempt")
		op := s.Operation
		op.Version++
		mustSetup(t, f.SetOperation(ctx, s.Key, op))
		rejected(t, ctx, f, s.Key, stale, app.ErrConflict, "stale operation version")
	})
	t.Run("effect-cas", func(t *testing.T) {
		// A retryable aggregate isolates the CAS check from an open-child refusal.
		s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.CancelBeforeDispatch)
		f, ctx := open(t, factory, s)
		stale := command(s, "new-attempt")
		stale.ExpectedEffectVersion--
		rejected(t, ctx, f, s.Key, stale, app.ErrConflict, "stale effect version")
	})
	t.Run("store-and-scoped-identity", func(t *testing.T) {
		changes := []struct {
			name   string
			change func(*app.AttemptKey)
		}{
			{"store-uuid", func(k *app.AttemptKey) { k.Store.UUID = "other-store" }},
			{"schema-version", func(k *app.AttemptKey) { k.Store.SchemaVersion++ }},
			{"canonicalization-version", func(k *app.AttemptKey) { k.Store.CanonicalizationVersion++ }},
			{"domain", func(k *app.AttemptKey) { k.Scope.ControlDomainID = "other-domain" }},
			{"scope", func(k *app.AttemptKey) { k.Scope.CoordinationID = "other-scope" }},
			{"placement", func(k *app.AttemptKey) { k.Scope.PlacementID = "other-placement" }},
			{"operation", func(k *app.AttemptKey) { k.Identity.OperationID = "other-operation" }},
			{"effect", func(k *app.AttemptKey) { k.Identity.EffectID = "other-effect" }},
			{"plan", func(k *app.AttemptKey) { k.Identity.PlanID = "other-plan" }},
			{"worker", func(k *app.AttemptKey) { k.WorkerID = "other-worker" }},
			{"epoch", func(k *app.AttemptKey) { k.Epoch++ }},
		}
		for _, change := range changes {
			t.Run(change.name, func(t *testing.T) {
				s := seed(t, 1)
				f, ctx := open(t, factory, s)
				wrong := command(s, "new-attempt")
				change.change(&wrong.Key)
				if _, err := f.Store.LoadAttempt(ctx, wrong.Key); err == nil {
					t.Fatal("load admitted foreign store/scope/identity/claim")
				}
				if !reflect.DeepEqual(s, inspect(t, ctx, f, s.Key)) {
					t.Fatal("rejected load changed persisted records")
				}
				rejected(t, ctx, f, s.Key, wrong, nil, "foreign store/scope/identity/claim")
			})
		}
	})
	t.Run("replaced-claim", func(t *testing.T) {
		for _, worker := range []string{"controller-1", "controller-2"} {
			t.Run(worker, func(t *testing.T) {
				s := seed(t, 1)
				f, ctx := open(t, factory, s)
				mustSetup(t, f.ReplaceClaim(ctx, s.Key, worker, s.Key.Epoch+1))
				rejected(t, ctx, f, s.Key, command(s, "new-attempt"), app.ErrConflict, "replaced worker epoch")
			})
		}
	})
	t.Run("expired-lease", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		mustSetup(t, f.ExpireClaim(ctx, s.Key))
		rejected(t, ctx, f, s.Key, command(s, "new-attempt"), app.ErrConflict, "expired lease")
	})
	t.Run("retry-gates-at-commit", func(t *testing.T) {
		for _, prior := range []struct {
			name   string
			events []attempt.Event
		}{
			{"open", nil},
			{"unknown", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain}},
			{"current-absence", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.CurrentAbsenceObserved}},
			{"denied", []attempt.Event{attempt.GuardDeny}},
			{"noop", []attempt.Event{attempt.GuardNoOp}},
			{"succeeded", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.EffectObserved}},
			{"attention-required", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
				attempt.ReconciliationStarted, attempt.EscalateReconciliation}},
		} {
			t.Run(prior.name, func(t *testing.T) {
				s := withHistory(t, seed(t, 1), prior.events...)
				f, ctx := open(t, factory, s)
				rejected(t, ctx, f, s.Key, command(s, "new-attempt"), nil, "retry without NO_EFFECT or pre-dispatch cancellation")
			})
		}
	})
	t.Run("attempt-id-unique-across-effects", func(t *testing.T) {
		first, second := seed(t, 1), seed(t, 2)
		f, ctx := open(t, factory, first, second)
		commitAndCheck(t, ctx, f, first, "shared-attempt-id")
		committed := inspect(t, ctx, f, first.Key)
		rejected(t, ctx, f, second.Key, command(second, "shared-attempt-id"), nil, "store-wide attempt ID")
		if !reflect.DeepEqual(committed, inspect(t, ctx, f, first.Key)) {
			t.Fatal("duplicate attempt ID changed its existing owner")
		}
		commitAndCheck(t, ctx, f, second, "second-attempt")
	})
	t.Run("concurrent-attempt-id-across-effects", func(t *testing.T) {
		first, second := seed(t, 1), seed(t, 2)
		f, ctx := open(t, factory, first, second)
		type answer struct {
			before app.AttemptSnapshot
			err    error
		}
		start, answers := make(chan struct{}), make(chan answer, 2)
		for _, s := range []app.AttemptSnapshot{first, second} {
			go func() { <-start; answers <- answer{s, f.Store.CommitAttempt(ctx, command(s, "shared-attempt-id"))} }()
		}
		close(start)
		winners := 0
		for range 2 {
			select {
			case got := <-answers:
				want := got.before
				if got.err == nil {
					winners++
					var err error
					want.Effect, err = got.before.Effect.BeginAttempt("shared-attempt-id")
					mustSetup(t, err)
				}
				if !reflect.DeepEqual(want, inspect(t, ctx, f, got.before.Key)) {
					t.Fatal("concurrent duplicate attempt ID changed records beyond its winner")
				}
			case <-ctx.Done():
				t.Fatal("concurrent duplicate attempt ID commits did not complete")
			}
		}
		if winners != 1 {
			t.Fatalf("concurrent duplicate attempt ID has %d winners", winners)
		}
	})
	t.Run("duplicate-attempt-id", func(t *testing.T) {
		s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.CancelBeforeDispatch)
		f, ctx := open(t, factory, s)
		rejected(t, ctx, f, s.Key, command(s, "old-attempt"), nil, "duplicate attempt ID")
	})
	t.Run("invalid-attempt-id", func(t *testing.T) {
		for _, id := range []string{"", " padded", "padded "} {
			t.Run(fmt.Sprintf("%q", id), func(t *testing.T) {
				s := seed(t, 1)
				f, ctx := open(t, factory, s)
				rejected(t, ctx, f, s.Key, command(s, id), nil, "invalid attempt ID")
			})
		}
	})
	t.Run("cancelled-context", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		cancelled, cancel := context.WithCancel(ctx)
		cancel()
		before := inspect(t, ctx, f, s.Key)
		if err := f.Store.CommitAttempt(cancelled, command(s, "new-attempt")); !errors.Is(err, context.Canceled) {
			t.Fatalf("cancelled commit was not rejected: %v", err)
		}
		if !reflect.DeepEqual(before, inspect(t, ctx, f, s.Key)) {
			t.Fatal("cancelled commit changed persisted records")
		}
	})
	t.Run("missing-effect-is-not-initialization", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		missing := command(s, "new-attempt")
		missing.Key.Identity.EffectID = "missing-effect"
		if _, err := f.Store.LoadAttempt(ctx, missing.Key); err == nil {
			t.Fatal("missing Effect load produced a usable record")
		}
		rejected(t, ctx, f, s.Key, missing, nil, "missing Effect")
		if _, err := f.Inspect(ctx, missing.Key); err == nil {
			t.Fatal("failed commit initialized a missing Effect")
		}
	})
	t.Run("concurrent-proposals", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		type answer struct {
			id  string
			err error
		}
		start, answers := make(chan struct{}), make(chan answer, 2)
		for _, id := range []string{"proposal-a", "proposal-b"} {
			go func() { <-start; answers <- answer{id, f.Store.CommitAttempt(ctx, command(s, id))} }()
		}
		close(start)
		winner, conflicts := "", 0
		for range 2 {
			select {
			case got := <-answers:
				if got.err == nil && winner == "" {
					winner = got.id
				} else if errors.Is(got.err, app.ErrConflict) {
					conflicts++
				} else {
					t.Fatalf("concurrent commit has no unique CAS winner: %v", got.err)
				}
			case <-ctx.Done():
				t.Fatal("concurrent commits did not complete")
			}
		}
		if winner == "" || conflicts != 1 {
			t.Fatal("concurrent commits have no unique CAS winner")
		}
		want := s
		var err error
		want.Effect, err = s.Effect.BeginAttempt(winner)
		mustSetup(t, err)
		if !reflect.DeepEqual(want, inspect(t, ctx, f, s.Key)) {
			t.Fatal("concurrent commits changed more than one Proposed attempt")
		}
	})
	t.Run("independent-composite-scopes", func(t *testing.T) {
		first, second := seed(t, 1), seed(t, 2)
		f, ctx := open(t, factory, first, second)
		wrong := command(first, "cross-domain")
		wrong.Key.Scope.ControlDomainID = second.Key.Scope.ControlDomainID
		rejected(t, ctx, f, first.Key, wrong, nil, "cross-domain operation")
		if !reflect.DeepEqual(second, inspect(t, ctx, f, second.Key)) {
			t.Fatal("foreign-domain rejection changed another scope")
		}
		commitAndCheck(t, ctx, f, first, "first-attempt")
		if !reflect.DeepEqual(second, inspect(t, ctx, f, second.Key)) {
			t.Fatal("one scope changed another scope")
		}
		commitAndCheck(t, ctx, f, second, "second-attempt")
	})
}

func open(t *testing.T, factory Factory, records ...app.AttemptSnapshot) (Fixture, context.Context) {
	t.Helper()
	f := factory(t, records)
	if f.Store == nil || f.Inspect == nil || f.SetOperation == nil || f.SetPlacement == nil || f.ReplaceClaim == nil || f.ExpireClaim == nil {
		t.Fatal("attemptstore: complete runtime/administrative fixture required")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	t.Cleanup(cancel)
	for _, record := range records {
		if !reflect.DeepEqual(record, inspect(t, ctx, f, record.Key)) {
			t.Fatal("fixture does not preserve seeded records")
		}
		loaded, err := f.Store.LoadAttempt(ctx, record.Key)
		if err != nil || !reflect.DeepEqual(record, loaded) {
			t.Fatalf("LoadAttempt lost consistent seeded records: %v", err)
		}
	}
	return f, ctx
}

func inspect(t *testing.T, ctx context.Context, f Fixture, key app.AttemptKey) app.AttemptSnapshot {
	t.Helper()
	s, err := f.Inspect(ctx, key)
	if err != nil {
		t.Fatalf("inspect persisted records: %v", err)
	}
	return s
}

func command(s app.AttemptSnapshot, id string) app.AttemptCommit {
	return app.AttemptCommit{Key: s.Key, ExpectedOperationVersion: s.Operation.Version,
		ExpectedEffectVersion: s.Effect.Version(), AttemptID: id}
}

func commitAndCheck(t *testing.T, ctx context.Context, f Fixture, before app.AttemptSnapshot, id string) {
	t.Helper()
	if err := f.Store.CommitAttempt(ctx, command(before, id)); err != nil {
		t.Fatalf("valid commit refused: %v", err)
	}
	want := before
	var err error
	want.Effect, err = before.Effect.BeginAttempt(id)
	mustSetup(t, err)
	if !reflect.DeepEqual(want, inspect(t, ctx, f, before.Key)) {
		t.Fatal("commit lost history or changed immutable context/authority")
	}
	loaded, err := f.Store.LoadAttempt(ctx, before.Key)
	if err != nil || !reflect.DeepEqual(want, loaded) {
		t.Fatalf("load did not observe committed records: %v", err)
	}
}

func rejected(t *testing.T, ctx context.Context, f Fixture, original app.AttemptKey, c app.AttemptCommit, want error, gate string) {
	t.Helper()
	before := inspect(t, ctx, f, original)
	err := f.Store.CommitAttempt(ctx, c)
	if err == nil {
		t.Fatalf("store admitted work through %s gate", gate)
	}
	if want != nil && !errors.Is(err, want) {
		t.Fatalf("store did not report %s rejection: %v", gate, err)
	}
	if !reflect.DeepEqual(before, inspect(t, ctx, f, original)) {
		t.Fatalf("rejected %s commit changed persisted records", gate)
	}
}

func mustSetup(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatalf("fixture setup failed: %v", err)
	}
}

func exactTarget(t *testing.T, fields target.Fields) target.TargetSpec {
	t.Helper()
	exact, err := target.New(fields)
	mustSetup(t, err)
	return exact
}

// seed is a scoped metadata fixture, independent of any lost or future SQL schema.
func seed(t *testing.T, number int) app.AttemptSnapshot {
	t.Helper()
	exact, err := target.New(target.Fields{ClusterIdentity: "registered-cluster", Namespace: "workloads",
		APIVersion: "apps/v1", Kind: "Deployment", Name: fmt.Sprintf("service-%d", number), Container: "app"})
	mustSetup(t, err)
	key := app.AttemptKey{Store: app.StoreIdentity{UUID: "fixture-store", SchemaVersion: 1, CanonicalizationVersion: 1},
		Scope:    app.Scope{ControlDomainID: fmt.Sprintf("domain-%d", number), PlacementID: "placement", CoordinationID: "scope"},
		WorkerID: "controller-1", Epoch: 7,
		Identity: effect.Identity{OperationID: fmt.Sprintf("operation-%d", number), EffectID: fmt.Sprintf("effect-%d", number), PlanID: fmt.Sprintf("plan-%d", number)}}
	m := plan.Metadata{Identity: key.Identity, Target: exact, IntentRef: "intent", IntentRevision: 42,
		PrincipalRef: "principal", ClientRequestID: fmt.Sprintf("request-%d", number), Transport: plan.DirectMTLS,
		OwnerRef: "owner", ArtifactAuthorizationRef: "authorization", DesiredStateRef: "template"}
	p, err := plan.NewCreate(m, plan.AbsenceSnapshot{Target: exact, ObservationRef: "absence"})
	mustSetup(t, err)
	e, err := effect.New(key.Identity)
	mustSetup(t, err)
	return app.AttemptSnapshot{Key: key,
		Placement: app.Placement{ClusterIdentity: "registered-cluster", Namespace: "workloads", Deployment: fmt.Sprintf("service-%d", number)},
		Operation: app.OperationSnapshot{ID: key.Identity.OperationID, Version: 12, State: app.OperationActive,
			Intent: app.AcceptedIntent{Target: exact, IntentRef: "intent", IntentRevision: 42, PrincipalRef: "principal",
				ClientRequestID: fmt.Sprintf("request-%d", number), Transport: plan.DirectMTLS, OwnerRef: "owner",
				ArtifactAuthorizationRef: "authorization", DesiredStateRef: "template"}},
		Plan: p, Effect: e}
}

func withHistory(t *testing.T, s app.AttemptSnapshot, events ...attempt.Event) app.AttemptSnapshot {
	t.Helper()
	var err error
	s.Effect, err = s.Effect.BeginAttempt("old-attempt")
	mustSetup(t, err)
	for _, event := range events {
		kinds := map[attempt.Event]effect.BasisKind{attempt.GuardAllow: effect.GuardDecisionRecord,
			attempt.GuardDeny: effect.GuardDecisionRecord, attempt.GuardNoOp: effect.GuardDecisionRecord,
			attempt.CancelBeforeDispatch: effect.CancellationRecord, attempt.DispatchCommitted: effect.AuthorizedCommandRecord,
			attempt.ResponseReceived: effect.ReceiptRecord, attempt.CurrentAbsenceObserved: effect.WitnessAbsenceRecord,
			attempt.NoEffectProven: effect.NoEffectProofRecord, attempt.EffectObserved: effect.WitnessEffectRecord,
			attempt.EscalateReconciliation: effect.EscalationRecord}
		input := effect.Input{Event: event}
		if kind := kinds[event]; kind != "" {
			input.Basis = effect.Basis{Kind: kind, Reference: "old-" + string(event),
				Binding: effect.Binding{Identity: s.Key.Identity, AttemptID: "old-attempt"}}
		}
		if event == attempt.GuardAllow {
			input.ReservationRef = "old-reservation"
		}
		s.Effect, err = s.Effect.Advance("old-attempt", input)
		mustSetup(t, err)
	}
	return s
}
