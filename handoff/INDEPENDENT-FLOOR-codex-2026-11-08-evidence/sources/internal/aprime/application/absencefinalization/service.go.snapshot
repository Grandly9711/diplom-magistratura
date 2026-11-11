// Package absencefinalization consumes one current selected signed absence and
// derives only reconciled_absent. It never proves historical no-effect, grants a
// retry, adopts a UID, releases a hold or signs an externally trusted outcome.
package absencefinalization

import (
	"context"
	"errors"
	"math"
	"regexp"
	"slices"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
	selection "pipeline-tool/internal/aprime/application/observationselection"
)

// State is the only verdict of this qualified observed-absence consumer.
const State = "reconciled_absent"

// ErrFinalization gives no confirmed terminal receipt for stale/foreign evidence.
var ErrFinalization = errors.New("observed absence finalization rejected or unavailable")
var identifier = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)

// Expected is retained work plus terminal CAS and a stable command ID. No caller
// supplies a verdict; SelectionID must identify the current immutable head.
type Expected struct {
	CommandID, SelectionID string
	Work                   match.Expected
	Conditions             selection.Conditions
}

// Snapshot joins a recorded selection with fresh locked evidence and conditions.
// The ledger authenticates scoped metadata; application verifies the actual bytes.
type Snapshot struct {
	Selected selection.Recorded
	Live     selection.Snapshot
}

// Authorization retains validated work privately for one exact terminal attempt.
// Zero values are invalid; copying does not bypass SQL Attempt/command uniqueness.
type Authorization struct {
	expected Expected
	binding  selection.Binding
	version  int64
	valid    bool
}

// Details returns reviewable metadata, never a constructible terminal capability.
func (a Authorization) Details() selection.Binding { return a.binding }

// Receipt confirms the database transition and proof COMMIT, not an external
// attestation. Missing acknowledgement never grants retry or proof of rollback.
type Receipt struct {
	CommandID, SelectionID, VerificationID, State, OperationState string
	Version, OperationVersion                                     int64
	FinalizedAt                                                   time.Time
}

// Ledger re-loads under parent/Attempt/evidence/trust/epoch locks, invokes verify,
// then atomically records the current signature check, state, journal and proofs.
// It returns no receipt on failed/uncertain COMMIT and never retries an Effect.
type Ledger interface {
	LoadAbsenceFinalization(context.Context, string, string) (Snapshot, error)
	CommitAbsenceFinalization(context.Context, Expected, selection.Binding, func(context.Context, Snapshot) error) (Receipt, error)
}

// Service owns actual signature/body verification and verdict derivation. The
// only state writer is the qualified ledger; there is no Kube or signing port.
type Service struct {
	ledger     Ledger
	verifier   obs.Verifier
	projection match.Projection
	scope      obs.Scope
	trust      obs.Trust
}

// New captures external trust and mandatory capabilities without I/O. Keys are
// detached; DB valid labels do not implement the verifier's authority boundary.
func New(ledger Ledger, verifier obs.Verifier, projection match.Projection, scope obs.Scope, trust obs.Trust) (*Service, error) {
	if ledger == nil || verifier == nil || projection == nil {
		return nil, ErrFinalization
	}
	trust.PublicKey = slices.Clone(trust.PublicKey)
	return &Service{ledger, verifier, projection, scope, trust}, nil
}

// Authorize authenticates the exact current selected observation and CAS pins.
// The final transaction must perform this same assessment again before writing.
func (s *Service) Authorize(ctx context.Context, e Expected) (Authorization, error) {
	if s == nil || !identifier.MatchString(e.CommandID) || !identifier.MatchString(e.SelectionID) {
		return Authorization{}, ErrFinalization
	}
	e.Work.Template = slices.Clone(e.Work.Template)
	snapshot, err := s.ledger.LoadAbsenceFinalization(ctx, e.Work.AttemptID, e.SelectionID)
	if err != nil {
		return Authorization{}, err
	}
	b, err := s.assess(ctx, e, snapshot)
	if err != nil {
		return Authorization{}, err
	}
	return Authorization{e, b, snapshot.Selected.Version, true}, nil
}

// Finalize repeats verification under the terminal transaction locks. Later
// evidence/selection, invalid checks, epoch or CAS changes cannot replace the
// authorized proof. The receipt is historical DB metadata, not a new use permit.
func (s *Service) Finalize(ctx context.Context, a Authorization) (Receipt, error) {
	if s == nil || !a.valid || ctx.Err() != nil {
		return Receipt{}, ErrFinalization
	}
	return s.ledger.CommitAbsenceFinalization(ctx, a.expected, a.binding, func(ctx context.Context, locked Snapshot) error {
		b, err := s.assess(ctx, a.expected, locked)
		if err != nil || b != a.binding || locked.Selected.Version != a.version {
			return ErrFinalization
		}
		return nil
	})
}
func (s *Service) assess(ctx context.Context, e Expected, snapshot Snapshot) (selection.Binding, error) {
	r := snapshot.Selected
	c := e.Conditions
	if c.AttemptVersion == math.MaxInt64 || c.OperationVersion == math.MaxInt64 || r.Version < 1 || r.Version != c.SelectionVersion || r.Conditions.SelectionVersion != r.Version-1 || r.Binding.SelectionID != e.SelectionID || r.Binding.Kind != selection.Kind || r.Conditions.AttemptState != c.AttemptState || r.Conditions.AttemptVersion != c.AttemptVersion || r.Conditions.OperationVersion != c.OperationVersion {
		return selection.Binding{}, ErrFinalization
	}
	b, err := selection.Assess(ctx, selection.Expected{SelectionID: e.SelectionID, Work: e.Work, Conditions: c}, snapshot.Live, s.scope, s.trust, s.verifier, s.projection)
	if err != nil || b != r.Binding || !snapshot.Live.Current.Stored.Context.DatabaseNow.Before(r.Binding.ValidUntil) {
		return selection.Binding{}, ErrFinalization
	}
	return b, nil
}
