// Package podoutcome verifies qualified present-Pod terminal proof and freezes
// a separate v2 outcome payload before KMS. No signer, mutation, binding, retry
// or publication capability is present; stored SQL assertions are untrusted.
package podoutcome

import (
	"context"
	"errors"
	"math"
	"regexp"
	"slices"
	"strings"
	"time"

	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	final "pipeline-tool/internal/aprime/application/podfinalization"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	selection "pipeline-tool/internal/aprime/application/podselection"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

const (
	// PredicateType is explicitly separate from the unchanged absence v1 profile.
	PredicateType = "https://example.invalid/aprime/verified-outcome/present-pod/v2"
	// AuthorityVersion and AuthorityPayloadType require a separately signed policy.
	AuthorityVersion = "aprime-outcome-authority/v2"
	// AuthorityPayloadType identifies the authorization document for the Pod outcome
	// signer. Verifiers authenticate it with the enrolled root before using the
	// outcome authority.
	AuthorityPayloadType = "application/vnd.aprime.outcome-authority.v2+json"
	// PayloadType is the in-toto DSSE media type; no signature is produced here.
	PayloadType = freeze.PayloadType
	// MaxPayloadBytes bounds the frozen Pod outcome payload using the same limit as
	// the shared freeze protocol. The encoded envelope has separate framing overhead.
	MaxPayloadBytes = freeze.MaxPayloadBytes
)

// ErrOutcome yields no confirmed payload or signing permission for foreign,
// stale, revoked, malformed or unconfirmed inputs. It never retries an effect.
var ErrOutcome = errors.New("qualified Pod outcome preparation or freeze rejected or unavailable")
var id = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Expected is authenticated CI/plan/terminal work retained outside candidate
// storage. The versions pin the confirmed terminal receipt, not a DB label.
type Expected struct {
	FinalizationID, PlanID, PlanDigest string
	AttemptVersion, OperationVersion   int64
	Context                            intake.Context
	Pod                                pod.Expected
}

// Proof is a coherent primary projection of terminal journal, selected exact
// bytes and current Witness context. It is not cryptographic verification.
type Proof struct {
	Completion                                  final.Completion
	Selected                                    selection.Recorded
	Current                                     pod.Stored
	Context                                     intake.Context
	PlanID, PlanDigest, TemplateDigest          string
	AttemptState, OperationState, OperationCode string
	AttemptVersion, OperationVersion            int64
}

// ExpectedFreeze adds only a stable recovery command. The first command wins;
// retries recover the same immutable Attempt payload, never regenerate its time.
type ExpectedFreeze struct {
	CommandID string
	Outcome   Expected
}

// Snapshot locks a current proof and the independent outcome-purpose registry
// mirror. IssuedAt reuses stored payload time or the current primary read time.
type Snapshot struct {
	Proof    Proof
	Registry freeze.Registry
	IssuedAt time.Time
}

// Document carries freshly verified exact proof, qualification and rooted v2
// policy to the deterministic codec. Its data is not a future signing token.
type Document struct {
	Expected              Expected
	Proof                 Proof
	QualificationEnvelope []byte
	Authority             freeze.Authority
	AuthorityEnvelope     []byte
	IssuedAt              time.Time
}

// Codec validates native v2 body/artifact and serializes the bounded Statement
// and exact DSSE PAE hashes. It has no clock, filesystem, signer or persistence.
type Codec interface {
	EncodePodOutcome(Document) (freeze.Candidate, error)
}

// Ledger reloads parent/terminal/proof/Witness/outcome-head locks in primary RC,
// runs check, then commits exact bytes and audit once. An uncertain commit is zero.
type Ledger interface {
	LoadPodOutcome(context.Context, string, string) (Snapshot, error)
	CommitPodOutcome(context.Context, ExpectedFreeze, string, func(context.Context, Snapshot) (freeze.Candidate, error)) (freeze.Receipt, error)
}

// Proposal privately freezes detached input and exact candidate bytes after
// preflight. Its zero value refuses; Freeze must derive the same bytes again.
type Proposal struct {
	expected  ExpectedFreeze
	candidate freeze.Candidate
	valid     bool
}

// Details returns detached unsigned review data, never KMS permission.
func (p Proposal) Details() freeze.Candidate { return clone(p.candidate) }

// Service composes actual Pod verification with rooted outcome authority and
// the sole payload writer. DB-only succeeded is insufficient on every path.
type Service struct {
	ledger   Ledger
	assessor selection.Assessor
	digester selection.Digester
	codec    Codec
	verifier freeze.AuthorityVerifier
	anchor   freeze.Anchor
	envelope []byte
}

// New captures explicit public policy pins. Scope, root purpose, currentness
// and separation from actual qualification/Witness roots are checked at use.
func New(l Ledger, a selection.Assessor, d selection.Digester, c Codec, v freeze.AuthorityVerifier, anchor freeze.Anchor, envelope []byte) (*Service, error) {
	if l == nil || a == nil || d == nil || c == nil || v == nil || len(envelope) == 0 || len(envelope) > 16384 {
		return nil, ErrOutcome
	}
	anchor.RootPublicKey = slices.Clone(anchor.RootPublicKey)
	return &Service{l, a, d, c, v, anchor, slices.Clone(envelope)}, nil
}

// Prepare produces only an opaque draft after actual current proof/policy
// checks. Even a prior favorable draft cannot waive the locked Freeze recheck.
func (s *Service) Prepare(ctx context.Context, e ExpectedFreeze) (Proposal, error) {
	if s == nil || ctx.Err() != nil || !id.MatchString(e.CommandID) {
		return Proposal{}, ErrOutcome
	}
	e.Outcome.Context = intake.CopyContext(e.Outcome.Context)
	e.Outcome.Pod.Work.Template = slices.Clone(e.Outcome.Pod.Work.Template)
	p, err := s.ledger.LoadPodOutcome(ctx, e.Outcome.FinalizationID, s.anchor.AuthorityID)
	if err != nil {
		return Proposal{}, ErrOutcome
	}
	c, err := s.assess(ctx, e.Outcome, p, p.IssuedAt)
	if err != nil {
		return Proposal{}, ErrOutcome
	}
	return Proposal{e, clone(c), true}, nil
}

// Freeze repeats actual authority/proof/CI checks inside the write locks and
// accepts only identical preflight bytes. A confirmed receipt remains metadata.
func (s *Service) Freeze(ctx context.Context, p Proposal) (freeze.Receipt, error) {
	if s == nil || !p.valid || ctx.Err() != nil {
		return freeze.Receipt{}, ErrOutcome
	}
	return s.ledger.CommitPodOutcome(ctx, p.expected, s.anchor.AuthorityID, func(ctx context.Context, live Snapshot) (freeze.Candidate, error) {
		c, err := s.assess(ctx, p.expected.Outcome, live, p.candidate.IssuedAt)
		if err != nil || !same(c, p.candidate) {
			return freeze.Candidate{}, ErrOutcome
		}
		return c, nil
	})
}

// VerifyFrozen is the future signer's mandatory exact-byte recheck. It rebuilds
// expected bytes from fresh proof/current authority and independent CI input;
// it never signs regenerated JSON or trusts saved digests/terminal labels.
func (s *Service) VerifyFrozen(ctx context.Context, e Expected, live Snapshot, stored freeze.FrozenPayload) (freeze.Candidate, error) {
	if s == nil || stored.AttemptID != e.Pod.Work.AttemptID || stored.PayloadType != PayloadType || live.IssuedAt.IsZero() {
		return freeze.Candidate{}, ErrOutcome
	}
	c, err := s.assess(ctx, e, live, live.IssuedAt)
	if err != nil || c.PayloadDigest != stored.PayloadDigest || c.SigningInputDigest != stored.SigningInputDigest || !slices.Equal(c.Payload, stored.Payload) || c.Authority.Policy.AuthorityID != stored.AuthorityID || c.Authority.Policy.Epoch != stored.AuthorityEpoch || c.Authority.Policy.Revision != stored.AuthorityRevision {
		return freeze.Candidate{}, ErrOutcome
	}
	return clone(c), nil
}

func (s *Service) assess(ctx context.Context, e Expected, p Snapshot, issued time.Time) (freeze.Candidate, error) {
	f, r, b, c := p.Proof.Completion, p.Proof.Selected, p.Proof.Completion.Binding, p.Proof.Completion.Conditions
	proof := p.Proof
	now := proof.Current.Context.DatabaseNow
	if ctx.Err() != nil || !final.ValidExpected(final.Expected{CommandID: e.FinalizationID, SelectionID: f.SelectionID, PlanID: e.PlanID, PlanDigest: e.PlanDigest, Context: e.Context, Pod: e.Pod}) || e.AttemptVersion < 1 || e.OperationVersion < 1 ||
		!intake.SameContext(e.Context, proof.Context) || !intake.SameContext(e.Context, f.Context) || proof.PlanID != e.PlanID || f.PlanID != e.PlanID || proof.PlanDigest != e.PlanDigest || f.PlanDigest != e.PlanDigest || proof.TemplateDigest != e.Pod.Work.TemplateDigest || f.TemplateDigest != proof.TemplateDigest {
		return freeze.Candidate{}, ErrOutcome
	}
	if proof.AttemptState != final.State || proof.OperationState != final.State || proof.OperationCode != "Succeeded" || proof.AttemptVersion != e.AttemptVersion || proof.OperationVersion != e.OperationVersion || f.CommandID != e.FinalizationID || f.State != final.State || f.OperationState != final.State || f.Version != e.AttemptVersion || f.OperationVersion > proof.OperationVersion || f.OperationVersion <= c.OperationVersion || c.AttemptState != "verifying" || c.AttemptVersion < 0 || c.AttemptVersion == math.MaxInt64 || c.AttemptVersion+1 != f.Version || c.OperationVersion < 0 || c.FenceEpoch < 1 || c.SelectionVersion != f.SelectionVersion {
		return freeze.Candidate{}, ErrOutcome
	}
	if r.Binding != b || r.Version < 1 || r.Version != f.SelectionVersion || r.Conditions.SelectionVersion != r.Version-1 || r.Conditions.AttemptState != c.AttemptState || r.Conditions.AttemptVersion != c.AttemptVersion || r.Conditions.OperationVersion != c.OperationVersion || r.Conditions.FenceEpoch != c.FenceEpoch || f.SelectionID != b.SelectionID || f.VerificationID != b.VerificationID || r.RecordedAt.IsZero() || f.FinalizedAt.IsZero() || f.FinalizedAt.Before(r.RecordedAt) || r.RecordedAt.Before(proof.Current.Receipt.ReceivedAt) || now.Before(f.FinalizedAt) {
		return freeze.Candidate{}, ErrOutcome
	}
	// The original selection deadline remains an upper bound. No active send
	// lease or fresh effect permission is acquired for terminal observation.
	conditions := c
	conditions.SelectionVersion = r.Version
	bound, err := selection.Assess(ctx, selection.Expected{SelectionID: f.SelectionID, Pod: e.Pod, Conditions: conditions, ControlDomainID: e.Context.Expected.ControlDomainID, ClusterIdentity: e.Context.Expected.ClusterIdentity}, selection.Snapshot{Current: proof.Current, Conditions: conditions, LeaseUntil: b.ValidUntil}, s.assessor, s.digester)
	if err != nil || bound != b || !f.FinalizedAt.Before(b.ValidUntil) || !strings.HasSuffix(b.ImageID, "@"+e.Context.Expected.ArtifactDigest) {
		return freeze.Candidate{}, ErrOutcome
	}
	// Get the opaque actually verified qualification for exact public evidence
	// and trust-root separation. This second assessment is fresh, never cached.
	checked, err := s.assessor.Assess(ctx, e.Pod, proof.Current)
	if err != nil || !checked.Qualification.Valid() || checked.Qualification.Binding() != b.Qualification || checked.Qualification.SeparateKeys().Outcome != s.anchor.RootKeyDigest || checked.Qualification.AuthorityDigest() == s.anchor.RootKeyDigest || b.KeyDigest == s.anchor.RootKeyDigest || checked.CheckedAt.Before(now) || !checked.CheckedAt.Before(b.ValidUntil) {
		return freeze.Candidate{}, ErrOutcome
	}
	a, err := s.verifier.VerifyAuthority(ctx, slices.Clone(s.envelope), s.anchor)
	if err != nil || !ValidAuthority(a, s.anchor, checked.Qualification.Spec(), e.Context.Expected.ControlDomainID, checked.CheckedAt) || Registry(a) != p.Registry || a.Policy.Scope.StoreID != e.Pod.Work.StoreID || a.Policy.Scope.ClusterID != proof.Current.Context.Challenge.Identity.ClusterID || a.Policy.Scope.Namespace != e.Context.Expected.Namespace || a.Policy.Scope.Deployment != e.Context.Expected.DeploymentName || a.Policy.Scope.Container != e.Context.Expected.Container || a.Policy.Scope.EndpointDigest != proof.Current.Context.Challenge.Identity.EndpointDigest || a.Policy.Scope.LeafSPKIDigest != proof.Current.Context.Challenge.Identity.LeafSPKIDigest {
		return freeze.Candidate{}, ErrOutcome
	}
	if issued.IsZero() || issued.Before(f.FinalizedAt) || issued.After(now) || issued.Before(a.Policy.IssuedAt) || issued.Before(a.Policy.NotBefore) || !issued.Before(a.Policy.NotAfter) {
		return freeze.Candidate{}, ErrOutcome
	}
	result, err := s.codec.EncodePodOutcome(Document{e, proof, checked.Qualification.Envelope(), a, slices.Clone(s.envelope), issued.UTC()})
	if err != nil || ctx.Err() != nil || len(result.Payload) == 0 || len(result.Payload) > MaxPayloadBytes || !hash.MatchString(result.PayloadDigest) || !hash.MatchString(result.SigningInputDigest) {
		return freeze.Candidate{}, ErrOutcome
	}
	return clone(result), nil
}

// Registry projects the authenticated policy for exact comparison with the
// SecurityOperator mirror. Neither projection nor mirror verifies signatures.
func Registry(a freeze.Authority) freeze.Registry {
	p := a.Policy
	return freeze.Registry{AuthorityID: p.AuthorityID, ScopeID: p.ScopeID, ControlDomainID: p.ControlDomainID, BundleDigest: a.BundleDigest, RootKeyDigest: a.RootKeyDigest, Purpose: p.Purpose, Status: p.Status, KeyID: p.KeyID, KeyRef: p.KeyRef, Algorithm: p.Algorithm, PublicKeyDigest: p.PublicKeyDigest, Epoch: p.Epoch, Revision: p.Revision}
}
func clone(c freeze.Candidate) freeze.Candidate {
	c.Payload = slices.Clone(c.Payload)
	c.AuthorityEnvelope = slices.Clone(c.AuthorityEnvelope)
	c.Authority.Policy.PublicKeySPKI = slices.Clone(c.Authority.Policy.PublicKeySPKI)
	return c
}
func same(a, b freeze.Candidate) bool {
	return a.PayloadDigest == b.PayloadDigest && a.SigningInputDigest == b.SigningInputDigest && slices.Equal(a.Payload, b.Payload) && slices.Equal(a.AuthorityEnvelope, b.AuthorityEnvelope)
}
