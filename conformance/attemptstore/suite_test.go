package attemptstore_test

import (
	"context"
	"sync"
	"testing"

	contracts "pipeline-tool/conformance/attemptstore"
	app "pipeline-tool/internal/aprime/application"
)

// modelStore is a test-only reference for validating the conformance suite.
// It checks commit gates independently of application.ProposeAttempt so omission
// of a storage gate cannot be hidden by that service helper. The mutex models
// one transaction; expired is an explicit assertion, not a real lease clock.
type modelStore struct {
	mu      sync.Mutex
	records map[recordKey]app.AttemptSnapshot
	expired map[recordKey]bool
}

// recordKey deliberately includes the ControlDomain and both scoped IDs. Two
// test records share placement/scope strings across domains and must not alias.
type recordKey struct {
	scope     app.Scope
	operation string
	effect    string
}

func slot(key app.AttemptKey) recordKey {
	return recordKey{scope: key.Scope, operation: key.Identity.OperationID, effect: key.Identity.EffectID}
}

func (s *modelStore) LoadAttempt(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if err := ctx.Err(); err != nil {
		return app.AttemptSnapshot{}, err
	}
	record, ok := s.records[slot(key)]
	if !ok {
		return app.AttemptSnapshot{}, app.ErrSnapshot
	}
	if record.Key.Store != key.Store {
		return app.AttemptSnapshot{}, app.ErrStoreIdentity
	}
	if record.Key != key {
		return app.AttemptSnapshot{}, app.ErrSnapshot
	}
	return record, nil
}

func (s *modelStore) CommitAttempt(ctx context.Context, c app.AttemptCommit) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if err := ctx.Err(); err != nil {
		return err
	}
	index := slot(c.Key)
	record, ok := s.records[index]
	if !ok {
		return app.ErrSnapshot
	}
	if record.Key.Store != c.Key.Store {
		return app.ErrStoreIdentity
	}
	if record.Key.Scope != c.Key.Scope || record.Key.Identity != c.Key.Identity {
		return app.ErrSnapshot
	}
	if record.Key.WorkerID != c.Key.WorkerID || record.Key.Epoch != c.Key.Epoch || s.expired[index] {
		return app.ErrConflict
	}
	if record.Operation.Version != c.ExpectedOperationVersion {
		return app.ErrConflict
	}
	if record.Effect.Version() != c.ExpectedEffectVersion {
		return app.ErrConflict
	}
	if record.Operation.State != app.OperationActive || record.Operation.CancelRequested || record.Operation.Superseded {
		return app.ErrOperationInactive
	}
	metadata := record.Plan.Metadata()
	if err := record.Plan.MatchesEffect(record.Effect); err != nil {
		return err
	}
	if record.Operation.ID != c.Key.Identity.OperationID {
		return app.ErrSnapshot
	}
	intent := record.Operation.Intent
	if intent.Target != metadata.Target || intent.IntentRef != metadata.IntentRef ||
		intent.IntentRevision != metadata.IntentRevision || intent.PrincipalRef != metadata.PrincipalRef ||
		intent.ClientRequestID != metadata.ClientRequestID || intent.Transport != metadata.Transport ||
		intent.OwnerRef != metadata.OwnerRef || intent.ArtifactAuthorizationRef != metadata.ArtifactAuthorizationRef ||
		intent.DesiredStateRef != metadata.DesiredStateRef {
		return app.ErrIntentMismatch
	}
	fields := metadata.Target.Fields()
	if record.Placement != (app.Placement{ClusterIdentity: fields.ClusterIdentity,
		Namespace: fields.Namespace, Deployment: fields.Name}) {
		return app.ErrSnapshot
	}
	// Attempt identifiers belong to this store, including other Effects/scopes.
	for _, existing := range s.records {
		for _, previous := range existing.Effect.Attempts() {
			if previous.ID == c.AttemptID {
				return app.ErrConflict
			}
		}
	}
	next, err := record.Effect.BeginAttempt(c.AttemptID)
	if err != nil {
		return err
	}
	record.Effect = next
	s.records[index] = record
	return nil
}

// modelFixture gives the suite administrative hooks distinct from the runtime
// port. All backing records are synthetic. No production adapter is installed.
func modelFixture(t *testing.T, records []app.AttemptSnapshot) contracts.Fixture {
	t.Helper()
	s := &modelStore{records: make(map[recordKey]app.AttemptSnapshot), expired: make(map[recordKey]bool)}
	for _, record := range records {
		s.records[slot(record.Key)] = record
	}
	return contracts.Fixture{Store: s,
		Inspect: func(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {
			s.mu.Lock()
			defer s.mu.Unlock()
			if err := ctx.Err(); err != nil {
				return app.AttemptSnapshot{}, err
			}
			record, ok := s.records[slot(key)]
			if !ok {
				return app.AttemptSnapshot{}, app.ErrSnapshot
			}
			return record, nil
		},
		SetOperation: func(ctx context.Context, key app.AttemptKey, operation app.OperationSnapshot) error {
			s.mu.Lock()
			defer s.mu.Unlock()
			record, ok := s.records[slot(key)]
			if !ok {
				return app.ErrSnapshot
			}
			record.Operation = operation
			s.records[slot(key)] = record
			return nil
		},
		SetPlacement: func(ctx context.Context, key app.AttemptKey, placement app.Placement) error {
			s.mu.Lock()
			defer s.mu.Unlock()
			if contextError := ctx.Err(); contextError != nil {
				return contextError
			}
			record, ok := s.records[slot(key)]
			if !ok {
				return app.ErrSnapshot
			}
			record.Placement = placement
			s.records[slot(key)] = record
			return nil
		},
		ReplaceClaim: func(ctx context.Context, key app.AttemptKey, worker string, epoch int64) error {
			s.mu.Lock()
			defer s.mu.Unlock()
			record, ok := s.records[slot(key)]
			if !ok {
				return app.ErrSnapshot
			}
			record.Key.WorkerID, record.Key.Epoch = worker, epoch
			s.records[slot(key)] = record
			return nil
		},
		ExpireClaim: func(ctx context.Context, key app.AttemptKey) error {
			s.mu.Lock()
			defer s.mu.Unlock()
			s.expired[slot(key)] = true
			return nil
		}}
}

func TestReferenceModelSatisfiesAttemptStoreContract(t *testing.T) {
	contracts.Run(t, modelFixture)
}
