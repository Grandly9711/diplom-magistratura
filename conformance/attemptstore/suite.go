package attemptstore

import (
	"context"
	"errors"
	"fmt"
	"reflect"
	"slices"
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
// InspectJournal independently reads exact persisted entries in their committed
// order, not an invented log reconstructed from the aggregate projection.
// SetJournal replaces only entries behind the unchanged projection/version for
// corruption tests. It is privileged fault injection, not a runtime journal
// rewrite API. Restoring the exact journal must restore valid load/commit;
// setup must not mask the history gate by changing claim or other records.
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
	Store          app.AttemptStore
	Inspect        func(context.Context, app.AttemptKey) (app.AttemptSnapshot, error)
	InspectJournal func(context.Context, app.AttemptKey) ([]effect.JournalEntry, error)
	SetJournal     func(context.Context, app.AttemptKey, []effect.JournalEntry) error
	SetOperation   func(context.Context, app.AttemptKey, app.OperationSnapshot) error
	SetPlacement   func(context.Context, app.AttemptKey, app.Placement) error
	ReplaceClaim   func(context.Context, app.AttemptKey, string, int64) error
	ExpireClaim    func(context.Context, app.AttemptKey) error
}

// Factory creates an isolated adapter fixture from exact event seeds. Each
// subtest calls it afresh; implementations must not reset a working database or
// infer a replacement history from a projection. The factory may translate the
// records to its accepted schema; backing records and cleanup are its responsibility.
type Factory func(*testing.T, []Seed) Fixture

// Run applies the AttemptStore proposal contract directly to an adapter. It
// tests success, closed Operations, accepted-context changes, stale CAS,
// scope/store/claim mismatch, expired lease, retry restrictions, missing rows,
// store-wide AttemptID uniqueness, concurrent proposals and two independent
// scopes. Expired current claims retain read access without renewing write
// eligibility; replacement must supply a fresh live claim and reject old reads.
// Known gate rejections must leave the inspected records unchanged;
// transport/commit-response loss remains ambiguous and is outside these cases.
// The suite does not test audit/budget tables, DB roles, crash/restore durability, marker I/O
// or the correctness of proof records; those need additional adapter-specific tests.
func Run(t *testing.T, factory Factory) {
	t.Helper()
	if factory == nil {
		t.Fatal("attemptstore: fixture factory required")
	}
	t.Run("exact-event-seeds", func(t *testing.T) {
		for _, history := range []struct {
			name   string
			events []attempt.Event
		}{
			{"reconciled-twice", []attempt.Event{attempt.ReconciliationStarted, attempt.StillUnknown}},
			{"waited-twice", []attempt.Event{attempt.ObserveOrWait, attempt.ObserveOrWait}},
		} {
			t.Run(history.name, func(t *testing.T) {
				events := append([]attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain}, history.events...)
				events = append(events, attempt.ReconciliationStarted, attempt.NoEffectProven)
				s := withHistory(t, seed(t, 1), events...)
				f, ctx := open(t, factory, s)
				commitAndCheck(t, ctx, f, s, "new-attempt")
			})
		}
	})
	t.Run("commit-preserves-records", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		commitAndCheck(t, ctx, f, s, "new-attempt")
	})
	t.Run("journal-inspection-is-detached", func(t *testing.T) {
		s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain)
		f, ctx := open(t, factory, s)
		view := inspectJournal(t, ctx, f, s.Key)
		view[1].Input.Basis.Reference = "edited-view"
		view[2].EffectVersion++
		checkJournal(t, ctx, f, s)
		loaded, err := f.Store.LoadAttempt(ctx, s.Key)
		if err != nil || !reflect.DeepEqual(s.AttemptSnapshot, loaded) {
			t.Fatalf("journal inspection view changed runtime records: %v", err)
		}
	})
	t.Run("truncated-journal-at-use", func(t *testing.T) {
		for _, prior := range []struct {
			name   string
			events []attempt.Event
		}{
			{"cancelled", []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch}},
			{"no-effect", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven}},
		} {
			t.Run(prior.name, func(t *testing.T) {
				// The projection permits retry; its unchanged committed counter
				// contradicts the journal after removal of the terminal event.
				s := withHistory(t, seed(t, 1), prior.events...)
				neighbor := seed(t, 2)
				f, ctx := open(t, factory, s, neighbor)
				corrupt := s
				corrupt.journal = append([]effect.JournalEntry(nil), s.journal[:len(s.journal)-1]...)
				mustSetup(t, f.SetJournal(ctx, s.Key, corrupt.journal))
				checkRecoveryRecords(t, ctx, f, corrupt, neighbor)
				loaded, err := f.Store.LoadAttempt(ctx, s.Key)
				if err == nil || !reflect.DeepEqual(loaded, app.AttemptSnapshot{}) {
					t.Fatalf("load admitted a projection with truncated journal or exposed a result: %v", err)
				}
				checkRecoveryRecords(t, ctx, f, corrupt, neighbor)
				rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), nil, "truncated journal")
				checkRecoveryRecords(t, ctx, f, corrupt, neighbor)
				// Positive control detects a fault hook that also expired the
				// claim or changed hidden eligibility while corrupting history.
				mustSetup(t, f.SetJournal(ctx, s.Key, s.journal))
				checkRecoveryRecords(t, ctx, f, s, neighbor)
				loaded, err = f.Store.LoadAttempt(ctx, s.Key)
				if err != nil || !reflect.DeepEqual(s.AttemptSnapshot, loaded) {
					t.Fatalf("restored journal did not restore valid load: %v", err)
				}
				commitAndCheck(t, ctx, f, s, "new-attempt")
				checkRecoveryRecords(t, ctx, f, neighbor)
			})
		}
	})
	t.Run("substituted-journal-at-use", func(t *testing.T) {
		for _, prior := range []struct {
			name             string
			events, recorded []attempt.Event
		}{
			{"cancelled-vs-dispatched", []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch},
				[]attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted}},
			{"no-effect-vs-uncertain", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven},
				[]attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain}},
		} {
			t.Run(prior.name, func(t *testing.T) {
				// Both histories are valid and have identical counters. Only
				// the journal records possible dispatch without a retry basis.
				s := withHistory(t, seed(t, 1), prior.events...)
				recorded := withHistory(t, seed(t, 1), prior.recorded...)
				if len(recorded.journal) != len(s.journal) || recorded.Effect.Version() != s.Effect.Version() ||
					reflect.DeepEqual(recorded.Effect, s.Effect) {
					t.Fatal("substitution must change facts while preserving journal length and committed version")
				}
				neighbor := seed(t, 2)
				f, ctx := open(t, factory, s, neighbor)
				corrupt := s
				corrupt.journal = recorded.journal
				mustSetup(t, f.SetJournal(ctx, s.Key, corrupt.journal))
				checkRecoveryRecords(t, ctx, f, corrupt, neighbor)
				loaded, err := f.Store.LoadAttempt(ctx, s.Key)
				if err != nil {
					if !reflect.DeepEqual(app.AttemptSnapshot{}, loaded) {
						t.Fatal("substituted journal load exposed a result with an error")
					}
				} else if !reflect.DeepEqual(recorded.AttemptSnapshot, loaded) {
					t.Fatal("load returned projection facts absent from the valid journal")
				}
				checkRecoveryRecords(t, ctx, f, corrupt, neighbor)
				rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), nil, "substituted journal")
				checkRecoveryRecords(t, ctx, f, corrupt, neighbor)
				// Restoring entries must restore valid work, without repairing
				// cached projections or changing the original versions/claim.
				mustSetup(t, f.SetJournal(ctx, s.Key, s.journal))
				checkRecoveryRecords(t, ctx, f, s, neighbor)
				loaded, err = f.Store.LoadAttempt(ctx, s.Key)
				if err != nil || !reflect.DeepEqual(s.AttemptSnapshot, loaded) {
					t.Fatalf("restored substituted journal did not restore valid load: %v", err)
				}
				commitAndCheck(t, ctx, f, s, "new-attempt")
				checkRecoveryRecords(t, ctx, f, neighbor)
			})
		}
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
				if !reflect.DeepEqual(want.AttemptSnapshot, current) {
					t.Fatal("placement fixture changed versions or immutable context")
				}
				// Fresh CAS tokens leave only the Placement/Plan mismatch to refuse.
				rejected(t, ctx, f, s.Key, command(current, "new-attempt"), nil, "placement")
				if !reflect.DeepEqual(neighbor.AttemptSnapshot, inspect(t, ctx, f, neighbor.Key)) {
					t.Fatal("placement fault or rejected commit changed the neighboring scope")
				}
				// Restore placement to expose a fault hook that masked refusal by
				// changing hidden claim/lease state as well as the projection.
				mustSetup(t, f.SetPlacement(ctx, s.Key, s.Placement))
				commitAndCheck(t, ctx, f, s, "new-attempt")
				checkRecoveryRecords(t, ctx, f, neighbor)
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
		stale := command(s.AttemptSnapshot, "new-attempt")
		op := s.Operation
		op.Version++
		mustSetup(t, f.SetOperation(ctx, s.Key, op))
		rejected(t, ctx, f, s.Key, stale, app.ErrConflict, "stale operation version")
	})
	t.Run("effect-cas", func(t *testing.T) {
		// A retryable aggregate isolates the CAS check from an open-child refusal.
		s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.CancelBeforeDispatch)
		f, ctx := open(t, factory, s)
		stale := command(s.AttemptSnapshot, "new-attempt")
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
				wrong := command(s.AttemptSnapshot, "new-attempt")
				change.change(&wrong.Key)
				if _, err := f.Store.LoadAttempt(ctx, wrong.Key); err == nil {
					t.Fatal("load admitted foreign store/scope/identity/claim")
				}
				if !reflect.DeepEqual(s.AttemptSnapshot, inspect(t, ctx, f, s.Key)) {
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
				rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), app.ErrConflict, "replaced worker epoch")
			})
		}
	})
	t.Run("expired-lease", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		mustSetup(t, f.ExpireClaim(ctx, s.Key))
		rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), app.ErrConflict, "expired lease")
	})
	t.Run("expired-claim-read", func(t *testing.T) {
		s, neighbor := seed(t, 1), seed(t, 2)
		f, ctx := open(t, factory, s, neighbor)
		mustSetup(t, f.ExpireClaim(ctx, s.Key))
		checkRecoveryRecords(t, ctx, f, s, neighbor)
		loaded, err := f.Store.LoadAttempt(ctx, s.Key)
		if err != nil || !reflect.DeepEqual(s.AttemptSnapshot, loaded) {
			t.Fatalf("expired current claim lost inspectable records: %v", err)
		}
		checkRecoveryRecords(t, ctx, f, s, neighbor)
		// A read must neither renew the expired claim nor authorize a write.
		rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), app.ErrConflict, "expired claim after read")
		checkRecoveryRecords(t, ctx, f, s, neighbor)
		calls := &countedStore{AttemptStore: f.Store}
		proposal, err := recoveryService(t, calls, s.Key.Store).BeginAttempt(ctx, s.Key, "new-attempt")
		if !errors.Is(err, app.ErrConflict) {
			t.Fatalf("expired proposal did not preserve the lease rejection: %v", err)
		}
		noRecoveryResult(t, proposal)
		if calls.loads != 1 || calls.commits != 1 {
			t.Fatal("expired proposal retried or skipped the conditional store gate")
		}
		checkRecoveryRecords(t, ctx, f, s, neighbor)
		fresh := s
		fresh.Key.WorkerID, fresh.Key.Epoch = "controller-2", s.Key.Epoch+1
		mustSetup(t, f.ReplaceClaim(ctx, s.Key, fresh.Key.WorkerID, fresh.Key.Epoch))
		checkRecoveryRecords(t, ctx, f, fresh, neighbor)
		loaded, err = f.Store.LoadAttempt(ctx, s.Key)
		if err == nil || !reflect.DeepEqual(app.AttemptSnapshot{}, loaded) {
			t.Fatal("replacement admitted an expired reader's stale key or exposed a result")
		}
		loaded, err = f.Store.LoadAttempt(ctx, fresh.Key)
		if err != nil || !reflect.DeepEqual(fresh.AttemptSnapshot, loaded) {
			t.Fatalf("fresh replacement claim lost inspectable records: %v", err)
		}
		checkRecoveryRecords(t, ctx, f, fresh, neighbor)
		// ReplaceClaim promises a new live claim; a sticky expiry flag would
		// mask this control despite the correct worker/epoch and unchanged CAS.
		commitAndCheck(t, ctx, f, fresh, "new-attempt")
		checkRecoveryRecords(t, ctx, f, neighbor)
	})
	t.Run("expired-claim-key", func(t *testing.T) {
		for _, change := range []struct {
			name   string
			change func(*app.AttemptKey)
		}{
			{"foreign-worker", func(k *app.AttemptKey) { k.WorkerID = "controller-2" }},
			{"older-epoch", func(k *app.AttemptKey) { k.Epoch-- }},
			{"newer-epoch", func(k *app.AttemptKey) { k.Epoch++ }},
		} {
			t.Run(change.name, func(t *testing.T) {
				// Expiry permits inspection by the current key, not another
				// reader of the same Effect. A retryable history makes the
				// expiry gate the sole reason a later commit must still refuse.
				s := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.CancelBeforeDispatch)
				neighbor := seed(t, 2)
				f, ctx := open(t, factory, s, neighbor)
				mustSetup(t, f.ExpireClaim(ctx, s.Key))
				checkRecoveryRecords(t, ctx, f, s, neighbor)
				wrong := s.Key
				change.change(&wrong)
				loaded, err := f.Store.LoadAttempt(ctx, wrong)
				if err == nil || !reflect.DeepEqual(app.AttemptSnapshot{}, loaded) {
					t.Fatal("expiry admitted a foreign claim key or exposed a snapshot")
				}
				checkRecoveryRecords(t, ctx, f, s, neighbor)
				loaded, err = f.Store.LoadAttempt(ctx, s.Key)
				if err != nil || !reflect.DeepEqual(s.AttemptSnapshot, loaded) {
					t.Fatalf("expired current key lost inspectable records after a foreign read: %v", err)
				}
				checkRecoveryRecords(t, ctx, f, s, neighbor)
				// A refused foreign read must not secretly renew the valid key.
				rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), app.ErrConflict, "expired claim after foreign read")
				checkRecoveryRecords(t, ctx, f, s, neighbor)
			})
		}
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
				rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "new-attempt"), nil, "retry without NO_EFFECT or pre-dispatch cancellation")
			})
		}
	})
	t.Run("attempt-id-unique-across-effects", func(t *testing.T) {
		first, second := seed(t, 1), seed(t, 2)
		f, ctx := open(t, factory, first, second)
		commitAndCheck(t, ctx, f, first, "shared-attempt-id")
		committed := inspect(t, ctx, f, first.Key)
		rejected(t, ctx, f, second.Key, command(second.AttemptSnapshot, "shared-attempt-id"), nil, "store-wide attempt ID")
		if !reflect.DeepEqual(committed, inspect(t, ctx, f, first.Key)) {
			t.Fatal("duplicate attempt ID changed its existing owner")
		}
		commitAndCheck(t, ctx, f, second, "second-attempt")
	})
	t.Run("concurrent-attempt-id-across-effects", func(t *testing.T) {
		first, second := seed(t, 1), seed(t, 2)
		f, ctx := open(t, factory, first, second)
		// answer associates a concurrent commit result with the original effect
		// snapshot so the suite can inspect which effect accepted the contested
		// identifier.
		type answer struct {
			before scenarioRecord
			err    error
		}
		start, answers := make(chan struct{}), make(chan answer, 2)
		for _, s := range []scenarioRecord{first, second} {
			go func() {
				<-start
				answers <- answer{s, f.Store.CommitAttempt(ctx, command(s.AttemptSnapshot, "shared-attempt-id"))}
			}()
		}
		close(start)
		winners := 0
		for range 2 {
			select {
			case got := <-answers:
				want := got.before
				if got.err == nil {
					winners++
					want = beginHistory(t, got.before, "shared-attempt-id")
				}
				if !reflect.DeepEqual(want.AttemptSnapshot, inspect(t, ctx, f, got.before.Key)) {
					t.Fatal("concurrent duplicate attempt ID changed records beyond its winner")
				}
				checkJournal(t, ctx, f, want)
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
		rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, "old-attempt"), nil, "duplicate attempt ID")
	})
	t.Run("invalid-attempt-id", func(t *testing.T) {
		for _, id := range []string{"", " padded", "padded "} {
			t.Run(fmt.Sprintf("%q", id), func(t *testing.T) {
				s := seed(t, 1)
				f, ctx := open(t, factory, s)
				rejected(t, ctx, f, s.Key, command(s.AttemptSnapshot, id), nil, "invalid attempt ID")
			})
		}
	})
	t.Run("cancelled-context", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		cancelled, cancel := context.WithCancel(ctx)
		cancel()
		before := inspect(t, ctx, f, s.Key)
		if err := f.Store.CommitAttempt(cancelled, command(s.AttemptSnapshot, "new-attempt")); !errors.Is(err, context.Canceled) {
			t.Fatalf("cancelled commit was not rejected: %v", err)
		}
		if !reflect.DeepEqual(before, inspect(t, ctx, f, s.Key)) {
			t.Fatal("cancelled commit changed persisted records")
		}
	})
	t.Run("missing-effect-is-not-initialization", func(t *testing.T) {
		s := seed(t, 1)
		f, ctx := open(t, factory, s)
		missing := command(s.AttemptSnapshot, "new-attempt")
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
		// answer identifies the submitted proposal and its commit outcome so the suite
		// can match a successful result with the durable attempt history.
		type answer struct {
			id  string
			err error
		}
		start, answers := make(chan struct{}), make(chan answer, 2)
		for _, id := range []string{"proposal-a", "proposal-b"} {
			go func() { <-start; answers <- answer{id, f.Store.CommitAttempt(ctx, command(s.AttemptSnapshot, id))} }()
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
		want := beginHistory(t, s, winner)
		if !reflect.DeepEqual(want.AttemptSnapshot, inspect(t, ctx, f, s.Key)) {
			t.Fatal("concurrent commits changed more than one Proposed attempt")
		}
		checkJournal(t, ctx, f, want)
	})
	t.Run("independent-composite-scopes", func(t *testing.T) {
		first, second := seed(t, 1), seed(t, 2)
		f, ctx := open(t, factory, first, second)
		wrong := command(first.AttemptSnapshot, "cross-domain")
		wrong.Key.Scope.ControlDomainID = second.Key.Scope.ControlDomainID
		rejected(t, ctx, f, first.Key, wrong, nil, "cross-domain operation")
		if !reflect.DeepEqual(second.AttemptSnapshot, inspect(t, ctx, f, second.Key)) {
			t.Fatal("foreign-domain rejection changed another scope")
		}
		commitAndCheck(t, ctx, f, first, "first-attempt")
		if !reflect.DeepEqual(second.AttemptSnapshot, inspect(t, ctx, f, second.Key)) {
			t.Fatal("one scope changed another scope")
		}
		commitAndCheck(t, ctx, f, second, "second-attempt")
	})
}

func open(t *testing.T, factory Factory, records ...scenarioRecord) (Fixture, context.Context) {
	t.Helper()
	seeds := make([]Seed, len(records))
	for index, record := range records {
		seeds[index] = record.seed()
	}
	f := factory(t, seeds)
	if f.Store == nil || f.Inspect == nil || f.InspectJournal == nil || f.SetJournal == nil || f.SetOperation == nil || f.SetPlacement == nil || f.ReplaceClaim == nil || f.ExpireClaim == nil {
		t.Fatal("attemptstore: complete runtime/administrative fixture required")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	t.Cleanup(cancel)
	for _, record := range records {
		if !reflect.DeepEqual(record.AttemptSnapshot, inspect(t, ctx, f, record.Key)) {
			t.Fatal("fixture does not preserve seeded records")
		}
		loaded, err := f.Store.LoadAttempt(ctx, record.Key)
		if err != nil || !reflect.DeepEqual(record.AttemptSnapshot, loaded) {
			t.Fatalf("LoadAttempt lost consistent seeded records: %v", err)
		}
		checkJournal(t, ctx, f, record)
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

func inspectJournal(t *testing.T, ctx context.Context, f Fixture, key app.AttemptKey) []effect.JournalEntry {
	t.Helper()
	entries, err := f.InspectJournal(ctx, key)
	if err != nil {
		t.Fatalf("inspect persisted journal: %v", err)
	}
	return entries
}

func checkJournal(t *testing.T, ctx context.Context, f Fixture, want scenarioRecord) {
	t.Helper()
	if !slices.Equal(want.journal, inspectJournal(t, ctx, f, want.Key)) {
		t.Fatal("store lost exact journal inputs, order or versions")
	}
}

func command(s app.AttemptSnapshot, id string) app.AttemptCommit {
	return app.AttemptCommit{Key: s.Key, ExpectedOperationVersion: s.Operation.Version,
		ExpectedEffectVersion: s.Effect.Version(), AttemptID: id}
}

func commitAndCheck(t *testing.T, ctx context.Context, f Fixture, before scenarioRecord, id string) {
	t.Helper()
	if err := f.Store.CommitAttempt(ctx, command(before.AttemptSnapshot, id)); err != nil {
		t.Fatalf("valid commit refused: %v", err)
	}
	want := beginHistory(t, before, id)
	if !reflect.DeepEqual(want.AttemptSnapshot, inspect(t, ctx, f, before.Key)) {
		t.Fatal("commit lost history or changed immutable context/authority")
	}
	checkJournal(t, ctx, f, want)
	loaded, err := f.Store.LoadAttempt(ctx, before.Key)
	if err != nil || !reflect.DeepEqual(want.AttemptSnapshot, loaded) {
		t.Fatalf("load did not observe committed records: %v", err)
	}
}

func rejected(t *testing.T, ctx context.Context, f Fixture, original app.AttemptKey, c app.AttemptCommit, want error, gate string) {
	t.Helper()
	before := inspect(t, ctx, f, original)
	journal := append([]effect.JournalEntry(nil), inspectJournal(t, ctx, f, original)...)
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
	if !slices.Equal(journal, inspectJournal(t, ctx, f, original)) {
		t.Fatalf("rejected %s commit changed persisted journal", gate)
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
func seed(t *testing.T, number int) scenarioRecord {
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
	return scenarioRecord{AttemptSnapshot: app.AttemptSnapshot{Key: key,
		Placement: app.Placement{ClusterIdentity: "registered-cluster", Namespace: "workloads", Deployment: fmt.Sprintf("service-%d", number)},
		Operation: app.OperationSnapshot{ID: key.Identity.OperationID, Version: 12, State: app.OperationActive,
			Intent: app.AcceptedIntent{Target: exact, IntentRef: "intent", IntentRevision: 42, PrincipalRef: "principal",
				ClientRequestID: fmt.Sprintf("request-%d", number), Transport: plan.DirectMTLS, OwnerRef: "owner",
				ArtifactAuthorizationRef: "authorization", DesiredStateRef: "template"}},
		Plan: p, Effect: e}}
}

func withHistory(t *testing.T, s scenarioRecord, events ...attempt.Event) scenarioRecord {
	t.Helper()
	s = beginHistory(t, s, "old-attempt")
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
		s = advanceHistory(t, s, "old-attempt", input)
	}
	return s
}
