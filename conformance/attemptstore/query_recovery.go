package attemptstore

import (
	"context"
	"errors"
	"reflect"
	"testing"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// RunQueryRecovery exercises AttemptQueryService against a reopened runtime
// adapter, with Inspect as the independent record oracle. Adapter tests supply
// an isolated RecoveryFactory; all setup/fault hooks are required, never skipped.
// Reads must expose the actual proposal outcome and full historical context,
// including closed Operations and UNKNOWN attempts, without writes or retries.
// An expired current claim permits inspection; reads cannot renew it. A replaced
// claim key fails, and a new current key reads the same preserved history.
// NotRecorded is only a scoped read observation. The suite grants no retry,
// dispatch or proof authority and does not demonstrate real crash/WAL durability.
func RunQueryRecovery(t *testing.T, factory RecoveryFactory) {
	t.Helper()
	if factory == nil {
		t.Fatal("attemptstore: query recovery fixture factory required")
	}
	t.Run("ambiguous-proposal", func(t *testing.T) {
		for _, fault := range []CommitFault{FailBeforeCommit, LoseCommitResponse} {
			for _, failure := range []struct {
				name string
				err  error
			}{
				{"transport", errors.New("fixture: lost proposal acknowledgement")},
				{"cancelled", context.Canceled},
				{"deadline", context.DeadlineExceeded},
			} {
				for _, prior := range []struct {
					name   string
					events []attempt.Event
				}{
					{"first", nil},
					{"cancelled-child", []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch}},
					{"no-effect-child", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven}},
				} {
					t.Run(string(fault)+"/"+failure.name+"/"+prior.name, func(t *testing.T) {
						before, neighbor := seed(t, 1), seed(t, 2)
						if prior.events != nil {
							before = withHistory(t, before, prior.events...)
						}
						f, ctx := openQueryRecovery(t, factory, before, neighbor)
						mustSetup(t, f.InjectCommitFault(ctx, fault, failure.err))
						proposalCalls := &countedStore{AttemptStore: f.Store}
						requestCtx, requestCancel := context.WithCancel(ctx)
						defer requestCancel()
						got, err := recoveryService(t, proposalCalls, before.Key.Store).BeginAttempt(requestCtx, before.Key, "uncertain-proposal")
						requestCancel()
						if !errors.Is(err, failure.err) || errors.Is(err, app.ErrConflict) {
							t.Fatalf("query setup lost the ambiguous commit error: %v", err)
						}
						noRecoveryResult(t, got)
						if proposalCalls.loads != 1 || proposalCalls.commits != 1 {
							t.Fatal("query setup retried the ambiguous proposal")
						}
						want := before
						presence, recorded := app.AttemptNotRecorded, effect.AttemptSnapshot{}
						if fault == LoseCommitResponse {
							want = beginHistory(t, before, "uncertain-proposal")
							presence = app.AttemptRecorded
							history := want.Effect.Attempts()
							recorded = history[len(history)-1]
						}
						checkRecoveryRecords(t, ctx, f.Fixture, want, neighbor)
						query, calls := reopenQuery(t, ctx, f, before.Key.Store)
						mustSetup(t, f.InjectLoadError(ctx, failure.err))
						result, err := query.ReadAttempt(ctx, before.Key, "uncertain-proposal")
						if !errors.Is(err, failure.err) {
							t.Fatalf("query converted a failed read into presence/absence: %v", err)
						}
						zeroQueryResult(t, result)
						queryCalls(t, calls, 1)
						checkRecoveryRecords(t, ctx, f.Fixture, want, neighbor)
						checkQueryRead(t, ctx, query, want, "uncertain-proposal", presence, recorded)
						checkQueryRead(t, ctx, query, want, "missing-attempt", app.AttemptNotRecorded, effect.AttemptSnapshot{})
						loads := 3
						if prior.events != nil {
							checkQueryRead(t, ctx, query, want, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
							loads++
						}
						checkQueryRead(t, ctx, query, neighbor, "uncertain-proposal", app.AttemptNotRecorded, effect.AttemptSnapshot{})
						queryCalls(t, calls, loads+1)
						checkRecoveryRecords(t, ctx, f.Fixture, want, neighbor)
					})
				}
			}
		}
	})
	t.Run("closed-work", func(t *testing.T) {
		for _, lifecycle := range []struct {
			name   string
			change func(*app.OperationSnapshot)
		}{
			{"accepted", func(o *app.OperationSnapshot) { o.State = app.OperationAccepted }},
			{"completed", func(o *app.OperationSnapshot) { o.State = app.OperationCompleted }},
			{"rejected", func(o *app.OperationSnapshot) { o.State = app.OperationRejected }},
			{"cancelled", func(o *app.OperationSnapshot) { o.State = app.OperationCancelled }},
			{"superseded", func(o *app.OperationSnapshot) { o.State = app.OperationSuperseded }},
			{"unknown-state", func(o *app.OperationSnapshot) { o.State = "future-state" }},
			{"cancel-requested", func(o *app.OperationSnapshot) { o.CancelRequested = true }},
			{"superseded-flag", func(o *app.OperationSnapshot) { o.Superseded = true }},
		} {
			t.Run(lifecycle.name, func(t *testing.T) {
				before := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain)
				neighbor := seed(t, 2)
				f, ctx := openQueryRecovery(t, factory, before, neighbor)
				query, calls := reopenQuery(t, ctx, f, before.Key.Store)
				old := checkQueryRead(t, ctx, query, before, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
				want := before
				want.Operation.Version++
				lifecycle.change(&want.Operation)
				mustSetup(t, f.SetOperation(ctx, before.Key, want.Operation))
				checkQueryRead(t, ctx, query, want, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
				checkQueryRead(t, ctx, query, want, "missing-attempt", app.AttemptNotRecorded, effect.AttemptSnapshot{})
				queryCalls(t, calls, 3)
				if !reflect.DeepEqual(old.Snapshot, before.AttemptSnapshot) {
					t.Fatal("later lifecycle change mutated a detached query snapshot")
				}
				// A second client must observe the lifecycle change as well.
				fresh, freshCalls := reopenQuery(t, ctx, f, before.Key.Store)
				checkQueryRead(t, ctx, fresh, want, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
				queryCalls(t, freshCalls, 1)
				checkRecoveryRecords(t, ctx, f.Fixture, want, neighbor)
			})
		}
	})
	t.Run("expired-claim", func(t *testing.T) {
		for _, prior := range []struct {
			name      string
			state     app.OperationState
			events    []attempt.Event
			retryable bool
		}{
			{"unknown", app.OperationActive, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain}, false},
			{"closed-unknown", app.OperationCancelled, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain}, false},
			{"cancelled-child", app.OperationActive, []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch}, true},
			{"no-effect-child", app.OperationActive, []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven}, true},
		} {
			t.Run(prior.name, func(t *testing.T) {
				before := withHistory(t, seed(t, 1), prior.events...)
				before.Operation.State = prior.state
				neighbor := seed(t, 2)
				f, ctx := openQueryRecovery(t, factory, before, neighbor)
				mustSetup(t, f.ExpireClaim(ctx, before.Key))
				query, calls := reopenQuery(t, ctx, f, before.Key.Store)
				// Expiry leaves historical inspection available under the current
				// key, including UNKNOWN's marker and a closed Operation's context.
				checkQueryRead(t, ctx, query, before, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
				checkQueryRead(t, ctx, query, before, "missing-attempt", app.AttemptNotRecorded, effect.AttemptSnapshot{})
				checkQueryRead(t, ctx, query, neighbor, "missing-attempt", app.AttemptNotRecorded, effect.AttemptSnapshot{})
				queryCalls(t, calls, 3)
				checkRecoveryRecords(t, ctx, f.Fixture, before, neighbor)
				if prior.retryable {
					// All new-work gates except lease are valid. If reading renewed
					// it, this otherwise permitted proposal would wrongly commit.
					rejected(t, ctx, f.Fixture, before.Key, command(before.AttemptSnapshot, "new-attempt"), app.ErrConflict, "expired claim after query")
					checkRecoveryRecords(t, ctx, f.Fixture, before, neighbor)
				}
				fresh := before
				fresh.Key.WorkerID, fresh.Key.Epoch = "controller-2", before.Key.Epoch+1
				mustSetup(t, f.ReplaceClaim(ctx, before.Key, fresh.Key.WorkerID, fresh.Key.Epoch))
				result, err := query.ReadAttempt(ctx, before.Key, "old-attempt")
				if err == nil {
					t.Fatal("expired reader retained a replaced claim key")
				}
				zeroQueryResult(t, result)
				checkQueryRead(t, ctx, query, fresh, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
				queryCalls(t, calls, 5)
				second, secondCalls := reopenQuery(t, ctx, f, before.Key.Store)
				checkQueryRead(t, ctx, second, fresh, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
				queryCalls(t, secondCalls, 1)
				checkRecoveryRecords(t, ctx, f.Fixture, fresh, neighbor)
			})
		}
	})
	t.Run("claim-change", func(t *testing.T) {
		before := withHistory(t, seed(t, 1), attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain)
		neighbor := seed(t, 2)
		f, ctx := openQueryRecovery(t, factory, before, neighbor)
		query, calls := reopenQuery(t, ctx, f, before.Key.Store)
		checkQueryRead(t, ctx, query, before, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
		want := before
		want.Key.WorkerID, want.Key.Epoch = "controller-2", before.Key.Epoch+1
		mustSetup(t, f.ReplaceClaim(ctx, before.Key, want.Key.WorkerID, want.Key.Epoch))
		result, err := query.ReadAttempt(ctx, before.Key, "old-attempt")
		if err == nil {
			t.Fatal("query exposed records under a stale scoped claim key")
		}
		zeroQueryResult(t, result)
		checkQueryRead(t, ctx, query, want, "old-attempt", app.AttemptRecorded, before.Effect.Attempts()[0])
		queryCalls(t, calls, 3)
		checkRecoveryRecords(t, ctx, f.Fixture, want, neighbor)
	})
	t.Run("inconsistent-context", func(t *testing.T) {
		before, neighbor := seed(t, 1), seed(t, 2)
		f, ctx := openQueryRecovery(t, factory, before, neighbor)
		query, calls := reopenQuery(t, ctx, f, before.Key.Store)
		checkQueryRead(t, ctx, query, before, "missing-attempt", app.AttemptNotRecorded, effect.AttemptSnapshot{})
		want := before
		want.Operation.Version++
		want.Operation.Intent.ClientRequestID = "foreign-request"
		mustSetup(t, f.SetOperation(ctx, before.Key, want.Operation))
		result, err := query.ReadAttempt(ctx, before.Key, "missing-attempt")
		if err == nil {
			t.Fatal("query exposed inconsistent accepted context")
		}
		zeroQueryResult(t, result)
		queryCalls(t, calls, 2)
		checkRecoveryRecords(t, ctx, f.Fixture, want, neighbor)
	})
}

func openQueryRecovery(t *testing.T, factory RecoveryFactory, records ...scenarioRecord) (RecoveryFixture, context.Context) {
	t.Helper()
	var recovery RecoveryFixture
	_, ctx := open(t, func(t *testing.T, records []Seed) Fixture {
		recovery = factory(t, records)
		return recovery.Fixture
	}, records...)
	if recovery.InjectCommitFault == nil || recovery.InjectLoadError == nil || recovery.Reopen == nil {
		t.Fatal("attemptstore: complete query recovery hooks required")
	}
	return recovery, ctx
}

func reopenQuery(t *testing.T, ctx context.Context, f RecoveryFixture, identity app.StoreIdentity) (*app.AttemptQueryService, *countedStore) {
	t.Helper()
	store, err := f.Reopen(ctx)
	mustSetup(t, err)
	if store == nil {
		t.Fatal("query reopen returned no runtime store")
	}
	calls := &countedStore{AttemptStore: store}
	query, err := app.NewAttemptQueryService(calls, identity)
	mustSetup(t, err)
	return query, calls
}

func checkQueryRead(t *testing.T, ctx context.Context, query *app.AttemptQueryService, snapshot scenarioRecord,
	id string, presence app.AttemptPresence, recorded effect.AttemptSnapshot) app.AttemptReadResult {
	t.Helper()
	got, err := query.ReadAttempt(ctx, snapshot.Key, id)
	if err != nil {
		t.Fatalf("query refused inspectable records: %v", err)
	}
	want := app.AttemptReadResult{Snapshot: snapshot.AttemptSnapshot, AttemptID: id, Presence: presence, Attempt: recorded}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("query lost stored presence/history/context: %s", id)
	}
	return got
}

func queryCalls(t *testing.T, calls *countedStore, loads int) {
	t.Helper()
	if calls.loads != loads || calls.commits != 0 {
		t.Fatalf("query retried or wrote through the runtime port: loads=%d commits=%d; want loads=%d commits=0", calls.loads, calls.commits, loads)
	}
}

func zeroQueryResult(t *testing.T, got app.AttemptReadResult) {
	t.Helper()
	if !reflect.DeepEqual(got, app.AttemptReadResult{}) {
		t.Fatal("query failure exposed a usable result")
	}
}
