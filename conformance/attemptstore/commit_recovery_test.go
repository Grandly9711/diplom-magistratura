package attemptstore_test

import (
	"context"
	"errors"
	"sync"
	"testing"

	contracts "pipeline-tool/conformance/attemptstore"
	app "pipeline-tool/internal/aprime/application"
)

// recoveryFaults is one-shot model instrumentation shared by reopened clients.
// It models application-visible response loss, not database/server shutdown.
type recoveryFaults struct {
	mu          sync.Mutex
	commitFault contracts.CommitFault
	commitError error
	loadError   error
}

// recoveryClient preserves backing records across client recreation. The mutex
// model in suite_test.go remains authoritative; wrappers never cache proposals.
type recoveryClient struct {
	app.AttemptStore
	faults *recoveryFaults
}

func (s *recoveryClient) LoadAttempt(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {
	s.faults.mu.Lock()
	failure := s.faults.loadError
	s.faults.loadError = nil
	s.faults.mu.Unlock()
	if failure != nil {
		return app.AttemptSnapshot{}, failure
	}
	return s.AttemptStore.LoadAttempt(ctx, key)
}

func (s *recoveryClient) CommitAttempt(ctx context.Context, c app.AttemptCommit) error {
	s.faults.mu.Lock()
	fault, failure := s.faults.commitFault, s.faults.commitError
	s.faults.commitFault, s.faults.commitError = "", nil
	s.faults.mu.Unlock()
	if fault == contracts.FailBeforeCommit {
		return failure
	}
	if err := s.AttemptStore.CommitAttempt(ctx, c); err != nil {
		return err
	}
	if fault == contracts.LoseCommitResponse {
		return failure
	}
	return nil
}

// recoveryModelFixture reopens a client over the same in-memory backing model.
// Real adapters must provide their own fault points and reopen their real clients;
// successful tests here establish neither persistence nor process recovery.
func recoveryModelFixture(t *testing.T, records []app.AttemptSnapshot) contracts.RecoveryFixture {
	t.Helper()
	f := modelFixture(t, records)
	backing, faults := f.Store, &recoveryFaults{}
	f.Store = &recoveryClient{AttemptStore: backing, faults: faults}
	return contracts.RecoveryFixture{Fixture: f,
		InjectCommitFault: func(ctx context.Context, fault contracts.CommitFault, failure error) error {
			if err := ctx.Err(); err != nil {
				return err
			}
			faults.mu.Lock()
			defer faults.mu.Unlock()
			if (fault != contracts.FailBeforeCommit && fault != contracts.LoseCommitResponse) ||
				failure == nil || errors.Is(failure, app.ErrConflict) || faults.commitError != nil {
				return errors.New("fixture: invalid or already armed commit fault")
			}
			faults.commitFault, faults.commitError = fault, failure
			return nil
		},
		InjectLoadError: func(ctx context.Context, failure error) error {
			if err := ctx.Err(); err != nil {
				return err
			}
			faults.mu.Lock()
			defer faults.mu.Unlock()
			if failure == nil || faults.loadError != nil {
				return errors.New("fixture: invalid or already armed load fault")
			}
			faults.loadError = failure
			return nil
		},
		Reopen: func(ctx context.Context) (app.AttemptStore, error) {
			if err := ctx.Err(); err != nil {
				return nil, err
			}
			return &recoveryClient{AttemptStore: backing, faults: faults}, nil
		}}
}

func TestReferenceModelSatisfiesCommitRecoveryContract(t *testing.T) {
	contracts.RunCommitRecovery(t, recoveryModelFixture)
}
