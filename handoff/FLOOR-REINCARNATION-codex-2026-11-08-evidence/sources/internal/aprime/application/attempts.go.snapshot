package application

import (
	"context"
	"fmt"
	"strings"

	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
)

// AttemptService is wired by the composition root with a store and externally
// pinned identity. It coordinates one proposal, never an execution or retry loop.
// Its zero value is unusable; NewAttemptService checks the explicit configuration.
type AttemptService struct {
	store    AttemptStore
	expected StoreIdentity
}

// NewAttemptService binds the service to a store port and expected metadata.
// It performs no discovery, initialization or I/O. Adapters must be non-nil
// implementations; a typed nil inside the interface is a composition-root error.
func NewAttemptService(store AttemptStore, expected StoreIdentity) (*AttemptService, error) {
	if store == nil || !expected.valid() {
		return nil, ErrConfiguration
	}
	return &AttemptService{store: store, expected: expected}, nil
}

// BeginAttempt loads existing records, checks eligibility and requests one
// conditional commit. Success returns a Proposed, unreserved Effect snapshot.
// Every error returns no usable result, and no load/commit is automatically
// retried. A cancelled context before commit stops the proposal. Only the store
// can arbitrate concurrent cancellation/claim/version changes at commit time.
func (s *AttemptService) BeginAttempt(ctx context.Context, key AttemptKey, id string) (effect.Effect, error) {
	if s == nil || s.store == nil || !s.expected.valid() {
		return effect.Effect{}, ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return effect.Effect{}, err
	}
	if key.Store != s.expected {
		return effect.Effect{}, ErrStoreIdentity
	}
	if !key.valid() || !reference(id) {
		return effect.Effect{}, ErrRequest
	}
	snapshot, err := s.store.LoadAttempt(ctx, key)
	if err != nil {
		return effect.Effect{}, fmt.Errorf("load attempt: %w", err)
	}
	next, err := ProposeAttempt(key, snapshot, id)
	if err != nil {
		return effect.Effect{}, err
	}
	if err := ctx.Err(); err != nil {
		return effect.Effect{}, err
	}
	commit := AttemptCommit{Key: key, ExpectedOperationVersion: snapshot.Operation.Version,
		ExpectedEffectVersion: snapshot.Effect.Version(), AttemptID: id}
	if err := s.store.CommitAttempt(ctx, commit); err != nil {
		return effect.Effect{}, fmt.Errorf("commit attempt: %w", err)
	}
	return next, nil
}

// ProposeAttempt checks detached metadata and derives a local unreserved attempt.
// The service calls it before commit; an adapter may call it again on locked,
// reloaded records, alongside actual lease/CAS/authority checks. It does not
// authenticate fields or verify any referenced evidence. Errors return no usable
// result and preserve the input values, including dispatched/uncertain history.
func ProposeAttempt(key AttemptKey, snapshot AttemptSnapshot, id string) (effect.Effect, error) {
	if !key.valid() || !reference(id) {
		return effect.Effect{}, ErrRequest
	}
	if err := validateAttemptSnapshot(key, snapshot); err != nil {
		return effect.Effect{}, err
	}
	// Operation eligibility applies to new work, never to a recovery read.
	if snapshot.Operation.State != OperationActive || snapshot.Operation.CancelRequested || snapshot.Operation.Superseded {
		return effect.Effect{}, ErrOperationInactive
	}
	next, err := snapshot.Effect.BeginAttempt(id)
	if err != nil {
		return effect.Effect{}, err
	}
	return next, nil
}

// validateAttemptSnapshot checks the loaded store, scope, identity and accepted
// context for proposal and read callers after they validate the requested key.
// It grants no new-work eligibility and verifies no referenced proof; closed or
// uncertain work remains inspectable. Any mismatch returns an error before a
// caller can expose the snapshot or derive a new Attempt.
func validateAttemptSnapshot(key AttemptKey, snapshot AttemptSnapshot) error {
	if snapshot.Key.Store != key.Store {
		return ErrStoreIdentity
	}
	if snapshot.Key != key || snapshot.Operation.ID != key.Identity.OperationID ||
		snapshot.Operation.Version < 0 || snapshot.Effect.Identity() != key.Identity {
		return ErrSnapshot
	}
	if err := snapshot.Plan.MatchesEffect(snapshot.Effect); err != nil {
		return fmt.Errorf("stored plan: %w", err)
	}
	metadata := snapshot.Plan.Metadata()
	if snapshot.Operation.Intent != acceptedIntent(metadata) {
		return ErrIntentMismatch
	}
	targetFields := metadata.Target.Fields()
	if snapshot.Placement != (Placement{ClusterIdentity: targetFields.ClusterIdentity,
		Namespace: targetFields.Namespace, Deployment: targetFields.Name}) {
		return ErrSnapshot
	}
	return nil
}

func acceptedIntent(m plan.Metadata) AcceptedIntent {
	return AcceptedIntent{Target: m.Target, IntentRef: m.IntentRef, IntentRevision: m.IntentRevision,
		PrincipalRef: m.PrincipalRef, ClientRequestID: m.ClientRequestID, Transport: m.Transport,
		OwnerRef: m.OwnerRef, ArtifactAuthorizationRef: m.ArtifactAuthorizationRef, DesiredStateRef: m.DesiredStateRef}
}

func (s StoreIdentity) valid() bool {
	return reference(s.UUID) && s.SchemaVersion > 0 && s.CanonicalizationVersion > 0
}

func (k AttemptKey) valid() bool {
	_, err := effect.New(k.Identity)
	return err == nil && k.Store.valid() && reference(k.Scope.ControlDomainID) &&
		reference(k.Scope.PlacementID) && reference(k.Scope.CoordinationID) && reference(k.WorkerID) && k.Epoch > 0
}

func reference(value string) bool {
	return value != "" && strings.TrimSpace(value) == value
}
