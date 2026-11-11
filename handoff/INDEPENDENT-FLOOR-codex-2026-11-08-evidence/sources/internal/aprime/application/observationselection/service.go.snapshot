// Package observationselection freezes a typed observed-absence proposal and
// records it only after locked re-verification and CAS. It cannot finalize an
// Attempt, establish ownership, release holds, retry or sign an outcome.
package observationselection

import (
	"context"
	"errors"
	"math"
	"regexp"
	"slices"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
)

// Kind identifies current observed absence, never historical no-effect.
const Kind = "observed_current_absence/v1"

// ErrSelection returns no recorded permission on missing/foreign/stale inputs.
var ErrSelection = errors.New("observation selection rejected or unavailable")
var id = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)

// Conditions are caller-retained CAS pins. FenceEpoch is the current coordinator
// epoch, distinct from the historical Attempt epoch signed in the challenge.
type Conditions struct {
	AttemptState                                                   string
	AttemptVersion, OperationVersion, FenceEpoch, SelectionVersion int64
}

// Expected supplies authenticated retained work and a stable selection command ID.
// A lost COMMIT acknowledgement requires reading that ID, never blind mutation.
type Expected struct {
	SelectionID string
	Work        match.Expected
	Conditions  Conditions
}

// Snapshot contains one locked current round and its parent/version conditions.
// TemplateDigest belongs to the immutable admitted item, not the response body.
type Snapshot struct {
	Current        match.Current
	Conditions     Conditions
	TemplateDigest string
}

// Binding is the detached reviewable proposal metadata. It is public data, not
// a constructible recording capability or an external verified outcome.
type Binding struct {
	SelectionID, Kind, Profile                                                string
	StoreID, OperationID, EffectID, AttemptID, ResourceID                     string
	TargetDigest, TemplateDigest                                              string
	Round                                                                     int64
	RequestID, VerificationID, PayloadDigest, SignatureDigest, ResponseDigest string
	KeyID, KeyDigest, BundleDigest                                            string
	TrustEpoch                                                                int64
	ValidUntil                                                                time.Time
}

// Proposal is created only by Prepare after actual verification. Copies retain
// the same pins; SQL selection-version CAS prevents two recording effects.
// Its zero value is invalid. It contains no terminal-state or Kube capability.
type Proposal struct {
	expected Expected
	binding  Binding
	valid    bool
}

// Details returns metadata for review, without exposing retained mutable bytes.
func (p Proposal) Details() Binding { return p.binding }

// Receipt confirms a metadata selection COMMIT, not terminal classification or
// current usability. RecordedAt is DB time. Missing acknowledgement grants nothing.
type Receipt struct {
	SelectionID, Kind, VerificationID string
	Version, Round                    int64
	RecordedAt                        time.Time
}

// Recorded is historical selection metadata. Consumers must re-verify the same
// exact evidence and current head/conditions before deriving any terminal proof.
type Recorded struct {
	Binding    Binding
	Conditions Conditions
	Version    int64
	RecordedAt time.Time
}

// Ledger loads a snapshot, then locks parents/Attempt/evidence/trust for Commit.
// It invokes validate on the locked snapshot before writing and commits once.
// A failed callback, CAS or COMMIT returns no confirmed receipt and never retries.
type Ledger interface {
	LoadSelection(context.Context, string) (Snapshot, error)
	CommitSelection(context.Context, Expected, Binding, func(context.Context, Snapshot) error) (Receipt, error)
}

// Service uses current external trust plus the existing exact signature/body
// assessment. It owns no terminal writer, mutation or outcome signer.
type Service struct {
	ledger     Ledger
	verifier   obs.Verifier
	projection match.Projection
	scope      obs.Scope
	trust      obs.Trust
}

// New captures detached trust and mandatory ports without I/O. Authority and
// time are validated against each actual store snapshot, not a cached valid label.
func New(ledger Ledger, verifier obs.Verifier, projection match.Projection, scope obs.Scope, trust obs.Trust) (*Service, error) {
	if ledger == nil || verifier == nil || projection == nil {
		return nil, ErrSelection
	}
	trust.PublicKey = slices.Clone(trust.PublicKey)
	return &Service{ledger, verifier, projection, scope, trust}, nil
}

// Prepare returns one typed proposal for a current authenticated absence. A
// present object, including fields_match/unbound, has no proposal in this profile.
func (s *Service) Prepare(ctx context.Context, e Expected) (Proposal, error) {
	if s == nil || !id.MatchString(e.SelectionID) {
		return Proposal{}, ErrSelection
	}
	e.Work.Template = slices.Clone(e.Work.Template)
	snapshot, err := s.ledger.LoadSelection(ctx, e.Work.AttemptID)
	if err != nil {
		return Proposal{}, err
	}
	binding, err := s.evaluate(ctx, e, snapshot)
	if err != nil {
		return Proposal{}, err
	}
	return Proposal{e, binding, true}, nil
}

// Record re-verifies the frozen proposal inside the ledger's transaction. Any
// superseding round, state/version/epoch/selection change refuses before writing.
// A returned receipt is historical selection metadata, never an execution permit.
func (s *Service) Record(ctx context.Context, p Proposal) (Receipt, error) {
	if s == nil || !p.valid || p.binding.Kind != Kind || ctx.Err() != nil {
		return Receipt{}, ErrSelection
	}
	return s.ledger.CommitSelection(ctx, p.expected, p.binding, func(ctx context.Context, locked Snapshot) error {
		current, err := s.evaluate(ctx, p.expected, locked)
		if err != nil || current != p.binding {
			return ErrSelection
		}
		return nil
	})
}

func (s *Service) evaluate(ctx context.Context, e Expected, snapshot Snapshot) (Binding, error) {
	return Assess(ctx, e, snapshot, s.scope, s.trust, s.verifier, s.projection)
}

// Assess verifies one supplied coherent snapshot against retained work and CAS.
// Terminal consumers use this same actual-signature/body logic under their locks;
// returning a Binding alone neither records nor authorizes a terminal transition.
func Assess(ctx context.Context, e Expected, snapshot Snapshot, scope obs.Scope, trust obs.Trust, verifier obs.Verifier, projection match.Projection) (Binding, error) {
	c := e.Conditions
	if c != snapshot.Conditions || c.AttemptState != "verifying" || c.AttemptVersion < 0 || c.OperationVersion < 0 || c.FenceEpoch < 1 || c.SelectionVersion < 0 || c.SelectionVersion == math.MaxInt64 || snapshot.TemplateDigest != e.Work.TemplateDigest {
		return Binding{}, ErrSelection
	}
	r, err := match.Assess(ctx, e.Work, snapshot.Current, scope, trust, verifier, projection)
	if err != nil || r.DesiredState != "currently_absent" || r.Incarnation != "absent" || r.EffectHistory != "unknown" {
		return Binding{}, ErrSelection
	}
	stored := snapshot.Current.Stored
	until := stored.Context.Challenge.ExpiresAt
	for _, bound := range []time.Time{trust.NotAfter, stored.Receipt.ReceivedAt.Add(time.Duration(stored.Context.MaxAgeMilliseconds) * time.Millisecond)} {
		if bound.Before(until) {
			until = bound
		}
	}
	return Binding{SelectionID: e.SelectionID, Kind: Kind, Profile: match.Profile, StoreID: e.Work.StoreID, OperationID: e.Work.OperationID, EffectID: e.Work.EffectID, AttemptID: e.Work.AttemptID, ResourceID: e.Work.ResourceID, TargetDigest: e.Work.TargetDigest, TemplateDigest: e.Work.TemplateDigest, Round: r.Round, RequestID: r.RequestID, VerificationID: r.VerificationID, PayloadDigest: r.PayloadDigest, SignatureDigest: stored.Signed.SignatureDigest, ResponseDigest: r.ResponseDigest, KeyID: trust.KeyID, KeyDigest: trust.KeyDigest, BundleDigest: trust.BundleDigest, TrustEpoch: trust.Epoch, ValidUntil: until}, nil
}
