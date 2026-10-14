package application

import (
	"context"
	"errors"

	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// StoreIdentity is externally configured by the composition root, then compared
// with store metadata on load and commit. It is not discovered by trusting an
// empty database, nor does a matching UUID prove the store's integrity.
type StoreIdentity struct {
	UUID                    string
	SchemaVersion           int
	CanonicalizationVersion int
}

// Scope identifies the domain, placement and coordination scope for this work.
// The adapter must resolve these composite keys together, never by a bare ID.
type Scope struct {
	ControlDomainID string
	PlacementID     string
	CoordinationID  string
}

// Placement names the resource serialized by a scope. It excludes container:
// concurrent updates to different containers still address the same Deployment.
// The adapter resolves this tuple from the scoped placement record.
type Placement struct {
	ClusterIdentity string
	Namespace       string
	Deployment      string
}

// AttemptKey binds store selection to exact work and the worker's claimed epoch.
// WorkerID/Epoch are assertions, not credentials or a live lease. The store must
// authenticate/authorize reads and writes, and match the current worker/epoch.
// Lease expiry alone does not deny historical reads under that current key;
// every write additionally requires an unexpired lease. A read never renews it.
type AttemptKey struct {
	Store    StoreIdentity
	Scope    Scope
	WorkerID string
	Epoch    int64
	Identity effect.Identity
}

// OperationState is a store read projection for eligibility, not a new durable
// FSM or a caller-selected transition. Profile-specific admission/lifecycle gates
// must precede Active; e.g. GitOps pinning is outside this package's scope.
type OperationState string

const (
	// OperationAccepted awaits profile readiness and cannot start new attempts here.
	OperationAccepted OperationState = "accepted"
	// OperationActive permits local proposal, subject to all remaining gates.
	OperationActive OperationState = "active"
	// OperationCompleted cannot be reopened by a retryable child attempt.
	OperationCompleted OperationState = "completed"
	// OperationRejected includes profile refusal such as expired authorization.
	OperationRejected OperationState = "rejected"
	// OperationCancelled stops new attempts without erasing dispatched history.
	OperationCancelled OperationState = "cancelled"
	// OperationSuperseded allows classification of old work but no new attempts.
	OperationSuperseded OperationState = "superseded"
)

// AcceptedIntent retains the immutable accepted context independently of a Plan.
// The store resolves these fields from accepted records; matching references
// alone do not verify signatures, trust, pinned images or authorization expiry.
type AcceptedIntent struct {
	Target                   target.TargetSpec
	IntentRef                string
	IntentRevision           int64
	PrincipalRef             string
	ClientRequestID          string
	Transport                plan.TransportProfile
	OwnerRef                 string
	ArtifactAuthorizationRef string
	DesiredStateRef          string
}

// OperationSnapshot is authoritative read metadata for one logical request.
// Version changes whenever eligibility/context changes. CancelRequested and
// Superseded block proposals even while an old dispatched attempt is classified.
// The application cannot use this DTO to update or finish an Operation.
type OperationSnapshot struct {
	ID              string
	Version         int64
	State           OperationState
	CancelRequested bool
	Superseded      bool
	Intent          AcceptedIntent
}

// AttemptSnapshot is one detached, consistent load of immutable Plan and Effect
// plus the Operation, store, scope and placement records to which they belong.
// Matching these fields checks structure, not the adapter's trustworthiness.
type AttemptSnapshot struct {
	Key       AttemptKey
	Placement Placement
	Operation OperationSnapshot
	Plan      plan.ActionPlan
	Effect    effect.Effect
}

// AttemptCommit requests one new Proposed attempt on existing immutable records.
// It contains no replacement Plan, aggregate, verdict, Guard or dispatch marker.
// The adapter derives the transition itself from authoritative locked records.
type AttemptCommit struct {
	Key                      AttemptKey
	ExpectedOperationVersion int64
	ExpectedEffectVersion    int64
	AttemptID                string
}

// AttemptStore is consumed by AttemptService and implemented by a driven adapter.
// LoadAttempt reads a consistent snapshot without creating missing rows.
// It authenticates/authorizes the caller and checks the exact current key, but
// permits historical inspection after lease expiry. Reading neither renews the
// lease nor acquires another claim; a replaced worker/epoch fails with no snapshot.
// It reconstructs Effect through effect.Replay from exact ordered journal
// entries and their committed version. Invalid history returns an error and a
// zero snapshot; a projection cannot be used to invent missing lifecycle facts.
// CommitAttempt must atomically recheck expected store identity, composite scope,
// placement/intent/Plan relationship, active Operation, current authenticated
// worker epoch and unexpired lease, both versions, retry eligibility and unique
// AttemptID, then derive and persist exactly one Proposed attempt via Effect.
// The BeginAttempt journal entry and resulting projection/version are committed
// together; existing entries and original Advance Inputs are append-only.
// It must preserve immutable Plan/content/history and never reserve budgets or
// dispatch. Missing rows, failed gates, cancellation and conflicts fail closed.
// Nil means a durable commit. Any error leaves its outcome unconfirmed to the
// service; an adapter must not automatically retry an ambiguous commit. A caller
// must reload/reconcile before any explicit retry. ErrConflict denotes a known
// rejection without a write. This contract is not implemented PostgreSQL proof.
type AttemptStore interface {
	LoadAttempt(context.Context, AttemptKey) (AttemptSnapshot, error)
	CommitAttempt(context.Context, AttemptCommit) error
}

var (
	// ErrConfiguration rejects a missing port or invalid externally pinned store.
	ErrConfiguration = errors.New("application: invalid attempt service configuration")
	// ErrRequest rejects incomplete work, claim metadata or attempt identifiers.
	ErrRequest = errors.New("application: invalid attempt request")
	// ErrStoreIdentity rejects another store UUID/schema/canonicalization version.
	ErrStoreIdentity = errors.New("application: store identity mismatch")
	// ErrSnapshot rejects foreign scope, placement, identity or invalid versions.
	ErrSnapshot = errors.New("application: attempt snapshot mismatch")
	// ErrOperationInactive refuses new attempts for a non-active Operation.
	ErrOperationInactive = errors.New("application: operation does not permit new attempts")
	// ErrIntentMismatch rejects a Plan that differs from the accepted request.
	ErrIntentMismatch = errors.New("application: plan differs from accepted intent")
	// ErrConflict is a store rejection of stale Operation/Effect versions or claim.
	ErrConflict = errors.New("application: attempt commit conflict")
)
