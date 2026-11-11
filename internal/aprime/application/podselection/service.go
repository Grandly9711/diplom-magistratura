// Package podselection records an exact verified present-Pod proof reference
// for a future verdict-specific consumer. It changes no terminal state, binding,
// hold or budget and cannot authorize KMS, publication, retry or mutation.
package podselection

import (
	"context"
	"errors"
	"math"
	"regexp"
	"slices"
	"time"

	q "pipeline-tool/internal/aprime/application/platformqualification"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

// Kind is a distinct proof-selection kind. It is never a legacy absence proof.
const Kind = "qualified_present_pod/v1"

// ErrSelection yields no confirmed recording on stale, foreign, uncertain or
// unauthenticated input. It never converts missing evidence into success.
var ErrSelection = errors.New("qualified Pod selection rejected or unavailable")
var identifier = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Conditions are caller-retained state/version CAS pins. FenceEpoch identifies
// the current coordinator, separately from the historical Attempt/challenge.
type Conditions struct {
	AttemptState                                                   string
	AttemptVersion, OperationVersion, FenceEpoch, SelectionVersion int64
}

// Expected pins independently retained work/head/qualification and a stable
// selection ID. Neither a candidate DB record nor an observation selects pins.
type Expected struct {
	SelectionID string
	Pod         pod.Expected
	Conditions  Conditions
	// Optional independent CI pins used by verdict consumers. These constrain
	// verified qualification data; they neither select a key nor extend the wire.
	ControlDomainID, ClusterIdentity string
}

// Snapshot is a scoped primary RC context. The ledger must keep admitted parent,
// Attempt, current request/trust/store/fence locks through the recording COMMIT.
type Snapshot struct {
	Current    pod.Stored
	Conditions Conditions
	LeaseUntil time.Time
}

// Binding is reviewable exact-proof metadata, never a success/binding/KMS token.
// EnvelopeDigest binds the actual byte pair, not a signature hint or SQL label.
type Binding struct {
	SelectionID, Kind, Profile                               string
	StoreID, OperationID, EffectID, AttemptID, ResourceID    string
	TargetDigest, TemplateDigest                             string
	RequestID, VerificationID, PayloadDigest, EnvelopeDigest string
	DeploymentUID, ReplicaSetUID, PodUID, ImageID, NodeName  string
	KeyID, KeyDigest, BundleDigest                           string
	TrustEpoch                                               int64
	Head                                                     pod.Head
	Qualification                                            q.Binding
	ValidUntil                                               time.Time
}

// Receipt confirms historical selection metadata only. An uncertain COMMIT
// returns zero; recovery reads SelectionID and never blindly resubmits.
type Receipt struct {
	SelectionID, Kind, VerificationID string
	Version                           int64
	RecordedAt                        time.Time
}

// Recorded is immutable historical data and is readable after expiry/revocation.
// Future consumers must independently resolve the current head and reverify.
type Recorded struct {
	Binding    Binding
	Conditions Conditions
	Version    int64
	RecordedAt time.Time
}

// Ledger calls validate again on its newly locked context before writing exact
// metadata and advancing the selection head atomically, with no write retry.
type Ledger interface {
	LoadPodSelection(context.Context, string) (Snapshot, error)
	CommitPodSelection(context.Context, Expected, Binding, func(context.Context, Snapshot) error) (Receipt, error)
}

// Assessor owns actual new-frame crypto/projection and fresh external authority.
// It must use a separate clock connection while the ledger transaction is open.
type Assessor interface {
	Assess(context.Context, pod.Expected, pod.Stored) (pod.Assessment, error)
}

// Digester hashes exact bounded envelope bytes; it is not a signature verifier.
// The application uses it only after the independent Assessor succeeds.
type Digester interface {
	PodEnvelopeDigest(pod.Signed) (string, error)
}

// Proposal is minted by Prepare. Its zero value is invalid; the retained body
// is detached and Record must derive exactly the same binding under locks.
type Proposal struct {
	expected Expected
	binding  Binding
	valid    bool
}

// Details returns data for review, not a constructible recording capability.
func (p Proposal) Details() Binding { return p.binding }

// Service joins one qualified reader, actual verifier and transactional ledger.
// It has no terminal, Kubernetes, binding, outcome signer or publication port.
type Service struct {
	ledger   Ledger
	assessor Assessor
	digester Digester
}

// New requires explicit capabilities without I/O or accepting a DB valid label.
func New(ledger Ledger, assessor Assessor, digester Digester) (*Service, error) {
	if ledger == nil || assessor == nil || digester == nil {
		return nil, ErrSelection
	}
	return &Service{ledger, assessor, digester}, nil
}

// Prepare actually verifies one current coherent proof and caller CAS pins.
// A fields_match inspection without this protocol's recording cannot substitute.
func (s *Service) Prepare(ctx context.Context, e Expected) (Proposal, error) {
	if s == nil || !identifier.MatchString(e.SelectionID) {
		return Proposal{}, ErrSelection
	}
	e.Pod.Work.Template = slices.Clone(e.Pod.Work.Template)
	snapshot, err := s.ledger.LoadPodSelection(ctx, e.Pod.Work.AttemptID)
	if err != nil {
		return Proposal{}, ErrSelection
	}
	b, err := s.assess(ctx, e, snapshot)
	if err != nil {
		return Proposal{}, ErrSelection
	}
	return Proposal{e, b, true}, nil
}

// Record re-assesses freshly locked bytes/head/qualification and compares the
// prepared exact reference. Any intervening round/version/trust drift refuses.
func (s *Service) Record(ctx context.Context, p Proposal) (Receipt, error) {
	if s == nil || !p.valid || ctx.Err() != nil {
		return Receipt{}, ErrSelection
	}
	return s.ledger.CommitPodSelection(ctx, p.expected, p.binding, func(ctx context.Context, locked Snapshot) error {
		b, err := s.assess(ctx, p.expected, locked)
		if err != nil || b != p.binding {
			return ErrSelection
		}
		return nil
	})
}

func (s *Service) assess(ctx context.Context, e Expected, snapshot Snapshot) (Binding, error) {
	return Assess(ctx, e, snapshot, s.assessor, s.digester)
}

// Assess repeats actual crypto/projection/current authority for a supplied
// locked snapshot. Verdict consumers use the same rules; it does not load the
// latest round, record a selection or authorize a future terminal write itself.
func Assess(ctx context.Context, e Expected, snapshot Snapshot, assessor Assessor, digester Digester) (Binding, error) {
	if assessor == nil || digester == nil || !identifier.MatchString(e.SelectionID) {
		return Binding{}, ErrSelection
	}
	c := e.Conditions
	if ctx.Err() != nil || c != snapshot.Conditions || c.AttemptState != "verifying" || c.AttemptVersion < 0 || c.OperationVersion < 0 || c.FenceEpoch < 1 || c.SelectionVersion < 0 || c.SelectionVersion == math.MaxInt64 || snapshot.LeaseUntil.IsZero() {
		return Binding{}, ErrSelection
	}
	a, err := assessor.Assess(ctx, e.Pod, snapshot.Current)
	if err != nil || a.Result.Profile != pod.Profile || a.Result.DesiredState != "fields_match" || a.Result.EffectHistory != "unknown" || a.Result.AsOf.Before(snapshot.Current.Context.DatabaseNow) {
		return Binding{}, ErrSelection
	}
	if e.ControlDomainID != "" && a.ControlDomainID != e.ControlDomainID || e.ClusterIdentity != "" && a.ClusterIdentity != e.ClusterIdentity {
		return Binding{}, ErrSelection
	}
	until := a.ValidUntil
	if snapshot.LeaseUntil.Before(until) {
		until = snapshot.LeaseUntil
	}
	if until.IsZero() || a.CheckedAt.Before(snapshot.Current.Context.DatabaseNow) || !a.CheckedAt.Before(until) {
		return Binding{}, ErrSelection
	}
	envelope, err := digester.PodEnvelopeDigest(snapshot.Current.Signed)
	if err != nil || !hash.MatchString(envelope) {
		return Binding{}, ErrSelection
	}
	w, r, i := e.Pod.Work, a.Result, snapshot.Current.Context
	return Binding{SelectionID: e.SelectionID, Kind: Kind, Profile: pod.Profile, StoreID: w.StoreID, OperationID: w.OperationID, EffectID: w.EffectID, AttemptID: w.AttemptID, ResourceID: w.ResourceID, TargetDigest: w.TargetDigest, TemplateDigest: w.TemplateDigest,
		RequestID: r.RequestID, VerificationID: r.VerificationID, PayloadDigest: r.PayloadDigest, EnvelopeDigest: envelope, DeploymentUID: r.DeploymentUID, ReplicaSetUID: r.ReplicaSetUID, PodUID: r.PodUID, ImageID: r.ImageID, NodeName: e.Pod.NodeName,
		KeyID: i.KeyID, KeyDigest: i.KeyDigest, BundleDigest: i.BundleDigest, TrustEpoch: i.CurrentTrustEpoch, Head: e.Pod.Head, Qualification: e.Pod.Qualification, ValidUntil: until.UTC()}, nil
}
