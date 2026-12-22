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

// CommitFault selects a privileged test injection point, never a runtime error
// classification. The same returned error may accompany either stored outcome.
type CommitFault string

const (
	// FailBeforeCommit returns the injected error without applying the command.
	FailBeforeCommit CommitFault = "before_commit"
	// LoseCommitResponse applies the command, then loses its acknowledgement.
	LoseCommitResponse CommitFault = "response_lost"
)

// RecoveryFixture adds one-shot failures and a fresh runtime client to Fixture.
// Adapter tests supply real fault points through privileged setup hooks. Hooks
// must not replace CommitAttempt with a model or reset records during Reopen.
// InjectCommitFault affects the next valid commit only; InjectLoadError affects
// the next runtime load. Both must surface the supplied error through errors.Is.
// Reopen discards the original runtime client/session and opens another against
// the same backing store; Inspect remains an independent authoritative read.
// A successful model test proves neither process-crash nor WAL durability.
type RecoveryFixture struct {
	Fixture
	InjectCommitFault func(context.Context, CommitFault, error) error
	InjectLoadError   func(context.Context, error) error
	Reopen            func(context.Context) (app.AttemptStore, error)
}

// RecoveryFactory creates an isolated fixture with explicit fault support.
// Each scenario receives its own records and cleanup. Unsupported fault points
// must fail setup, not silently skip a required recovery case.
type RecoveryFactory func(*testing.T, []Seed) RecoveryFixture

// RunCommitRecovery tests proposal-commit ambiguity through AttemptService and
// a fresh runtime store client. An error returns no proposal and triggers no
// automatic retry. Recovery reads the stored outcome; an open committed proposal
// blocks another Attempt, whereas an unapplied proposal can be explicitly retried
// after a successful fresh read. Failed recovery reads cannot justify that retry.
// This tests no external dispatch, recovery-policy implementation, proof verifier,
// actual database crash/restore or isolation beyond the adapter under test.
func RunCommitRecovery(t *testing.T, factory RecoveryFactory) {
	t.Helper()
	if factory == nil {
		t.Fatal("attemptstore: recovery fixture factory required")
	}
	failures := []struct {
		name string
		err  error
	}{
		{"transport", errors.New("fixture: lost store response")},
		{"cancelled", context.Canceled},
		{"deadline", context.DeadlineExceeded},
	}
	for _, fault := range []CommitFault{FailBeforeCommit, LoseCommitResponse} {
		for _, failure := range failures {
			for _, prior := range []struct {
				name   string
				events []attempt.Event
			}{
				{"first", nil},
				{"cancelled-child", []attempt.Event{attempt.GuardAllow, attempt.CancelBeforeDispatch}},
				{"no-effect-child", []attempt.Event{attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven}},
			} {
				t.Run(string(fault)+"/"+failure.name+"/"+prior.name, func(t *testing.T) {
					s := seed(t, 1)
					if prior.events != nil {
						s = withHistory(t, s, prior.events...)
					}
					neighbor := seed(t, 2)
					var recovery RecoveryFixture
					f, ctx := open(t, func(t *testing.T, records []Seed) Fixture {
						recovery = factory(t, records)
						return recovery.Fixture
					}, s, neighbor)
					if recovery.InjectCommitFault == nil || recovery.InjectLoadError == nil || recovery.Reopen == nil {
						t.Fatal("attemptstore: complete recovery hooks required")
					}
					mustSetup(t, recovery.InjectCommitFault(ctx, fault, failure.err))
					calls := &countedStore{AttemptStore: f.Store}
					service := recoveryService(t, calls, s.Key.Store)
					requestCtx, requestCancel := context.WithCancel(ctx)
					t.Cleanup(requestCancel)
					got, err := service.BeginAttempt(requestCtx, s.Key, "uncertain-proposal")
					requestCancel()
					if !errors.Is(err, failure.err) || errors.Is(err, app.ErrConflict) {
						t.Fatalf("commit failure became success or a known rejection: %v", err)
					}
					noRecoveryResult(t, got)
					if calls.loads != 1 || calls.commits != 1 {
						t.Fatalf("ambiguous proposal automatically retried: loads=%d commits=%d", calls.loads, calls.commits)
					}
					want := s
					if fault == LoseCommitResponse {
						want = beginHistory(t, s, "uncertain-proposal")
					}
					checkRecoveryRecords(t, ctx, f, want, neighbor)

					// This context is independent of the request that lost its response.
					recoveryCtx, cancel := context.WithCancel(ctx)
					defer cancel()
					fresh, err := recovery.Reopen(recoveryCtx)
					mustSetup(t, err)
					if fresh == nil {
						t.Fatal("reopen returned no runtime store")
					}
					reopened := &countedStore{AttemptStore: fresh}
					service = recoveryService(t, reopened, s.Key.Store)
					readFailure := errors.New("fixture: recovery read unavailable")
					mustSetup(t, recovery.InjectLoadError(recoveryCtx, readFailure))
					got, err = service.BeginAttempt(recoveryCtx, s.Key, "after-read-failure")
					if !errors.Is(err, readFailure) || reopened.loads != 1 || reopened.commits != 0 {
						t.Fatalf("failed recovery read admitted or retried work: %v", err)
					}
					noRecoveryResult(t, got)
					checkRecoveryRecords(t, recoveryCtx, f, want, neighbor)
					loaded, err := reopened.LoadAttempt(recoveryCtx, s.Key)
					if err != nil || !reflect.DeepEqual(want.AttemptSnapshot, loaded) {
						t.Fatalf("fresh recovery load did not observe actual commit outcome: %v", err)
					}
					if fault == FailBeforeCommit {
						// The caller explicitly requests this after inspecting a fresh read.
						got, err = service.BeginAttempt(recoveryCtx, s.Key, "uncertain-proposal")
						if err != nil || reopened.loads != 3 || reopened.commits != 1 {
							t.Fatalf("explicit retry after unapplied commit did not succeed once: %v", err)
						}
						want = beginHistory(t, s, "uncertain-proposal")
						if !reflect.DeepEqual(want.Effect, got) {
							t.Fatal("explicit retry lost history or gained authority")
						}
					} else {
						for _, retry := range []struct {
							id   string
							want error
						}{
							{"uncertain-proposal", effect.ErrAttempt},
							{"different-proposal", effect.ErrRetry},
						} {
							got, err = service.BeginAttempt(recoveryCtx, s.Key, retry.id)
							if !errors.Is(err, retry.want) || reopened.commits != 0 {
								t.Fatalf("committed proposal was duplicated after response loss: %s: %v", retry.id, err)
							}
							noRecoveryResult(t, got)
						}
						// Direct store callers must also reject the stale original command.
						err = reopened.CommitAttempt(recoveryCtx, command(s.AttemptSnapshot, "uncertain-proposal"))
						if !errors.Is(err, app.ErrConflict) {
							t.Fatalf("replayed committed command was not a known conflict: %v", err)
						}
					}
					checkRecoveryRecords(t, recoveryCtx, f, want, neighbor)
					loaded, err = reopened.LoadAttempt(recoveryCtx, s.Key)
					if err != nil || !reflect.DeepEqual(want.AttemptSnapshot, loaded) {
						t.Fatalf("final recovery load lost history or immutable context: %v", err)
					}
				})
			}
		}
	}
}

// countedStore observes service-to-port calls, not internal database statements.
// Scenarios are sequential; adapter-internal retries need their own fault tracing.
type countedStore struct {
	app.AttemptStore
	loads, commits int
}

// LoadAttempt records a read invocation before delegating to the underlying store. The
// suite uses this count when checking how the service recovers the result of an uncertain
// commit.
func (s *countedStore) LoadAttempt(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {
	s.loads++
	return s.AttemptStore.LoadAttempt(ctx, key)
}

// CommitAttempt counts every attempted commit, including a call that returns an error.
// The recovery scenario can therefore distinguish a confirming read from another
// attempted write.
func (s *countedStore) CommitAttempt(ctx context.Context, c app.AttemptCommit) error {
	s.commits++
	return s.AttemptStore.CommitAttempt(ctx, c)
}

func recoveryService(t *testing.T, store app.AttemptStore, identity app.StoreIdentity) *app.AttemptService {
	t.Helper()
	service, err := app.NewAttemptService(store, identity)
	mustSetup(t, err)
	return service
}

func noRecoveryResult(t *testing.T, got effect.Effect) {
	t.Helper()
	if !reflect.DeepEqual(effect.Effect{}, got) {
		t.Fatal("unconfirmed proposal exposed a usable result")
	}
}

func checkRecoveryRecords(t *testing.T, ctx context.Context, f Fixture, records ...scenarioRecord) {
	t.Helper()
	for _, want := range records {
		if !reflect.DeepEqual(want.AttemptSnapshot, inspect(t, ctx, f, want.Key)) {
			t.Fatalf("commit recovery changed stored outcome/history/context: %s", want.Key.Identity.EffectID)
		}
		checkJournal(t, ctx, f, want)
	}
}
