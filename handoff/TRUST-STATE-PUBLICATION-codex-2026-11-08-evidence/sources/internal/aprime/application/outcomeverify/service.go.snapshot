package outcomeverify

import (
	"context"
	"math"
	"slices"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
	selection "pipeline-tool/internal/aprime/application/observationselection"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	prep "pipeline-tool/internal/aprime/application/outcomepreparation"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

// Ports are offline pure verification/codec capabilities. No persistence,
// current-network lookup, signer, runtime key or publication port is accepted.
type Ports struct {
	Authority        freeze.AuthorityVerifier
	WitnessAuthority WitnessAuthorities
	States           States
	Envelope         Envelopes
	Document         Documents
	Witness          obs.Verifier
	Projection       match.Projection
}

// Config is trusted public bootstrap, fixed independently of a candidate. AsOf
// is the caller's assessment time, never derived from Controller IssuedAt. Exact
// signed-state pins/floors bound revocation knowledge at that time; no claim is
// made about unseen newer snapshots or the current wall clock.
type Config struct {
	Scope                                                  obs.Scope
	AsOf                                                   time.Time
	MaxSnapshotAgeMilliseconds, MaxEvidenceAgeMilliseconds int64
	Authority                                              freeze.Anchor
	OutcomeState, WitnessState                             StateAnchor
	WitnessBundleDigest                                    string
	AuthorityEnvelope, WitnessBundle                       []byte
	OutcomeStateEnvelope, WitnessStateEnvelope             []byte
}

// Service verifies one observed-absence outcome and nested Witness proof against
// independent expected CI data. Public buffers are detached at construction;
// verification failures return a zero result and never change external state.
type Service struct {
	ports  Ports
	config Config
}

// New fixes public roots, scope, time and snapshot policy without I/O. The two
// purpose roots must differ. Each state uses its own domain's authority root;
// key state cannot authorize a different purpose/root, self-selected by keyid.
func New(p Ports, c Config) (*Service, error) {
	if p.Authority == nil || p.WitnessAuthority == nil || p.States == nil || p.Envelope == nil || p.Document == nil || p.Witness == nil || p.Projection == nil ||
		c.AsOf.IsZero() || c.MaxSnapshotAgeMilliseconds < 1 || c.MaxSnapshotAgeMilliseconds > 86400000 || c.MaxEvidenceAgeMilliseconds < 1 || c.MaxEvidenceAgeMilliseconds > 600000 ||
		c.OutcomeState.Purpose != freeze.Purpose || c.WitnessState.Purpose != "observation_witness" || c.OutcomeState.ScopeID != c.Authority.ScopeID || c.WitnessState.ScopeID != c.Authority.ScopeID ||
		c.OutcomeState.ControlDomainID != c.Authority.ControlDomainID || c.WitnessState.ControlDomainID != c.Authority.ControlDomainID ||
		c.OutcomeState.RootKeyDigest != c.Authority.RootKeyDigest || !slices.Equal(c.OutcomeState.RootPublicKey, c.Authority.RootPublicKey) ||
		slices.Equal(c.Authority.RootPublicKey, c.WitnessState.RootPublicKey) || !digest.MatchString(c.WitnessBundleDigest) {
		return nil, ErrVerification
	}
	for _, blob := range [][]byte{c.AuthorityEnvelope, c.WitnessBundle, c.OutcomeStateEnvelope, c.WitnessStateEnvelope} {
		if len(blob) == 0 || len(blob) > 16384 {
			return nil, ErrVerification
		}
	}
	c.Authority.RootPublicKey = slices.Clone(c.Authority.RootPublicKey)
	c.OutcomeState.RootPublicKey = slices.Clone(c.OutcomeState.RootPublicKey)
	c.WitnessState.RootPublicKey = slices.Clone(c.WitnessState.RootPublicKey)
	c.AuthorityEnvelope = slices.Clone(c.AuthorityEnvelope)
	c.WitnessBundle = slices.Clone(c.WitnessBundle)
	c.OutcomeStateEnvelope = slices.Clone(c.OutcomeStateEnvelope)
	c.WitnessStateEnvelope = slices.Clone(c.WitnessStateEnvelope)
	return &Service{p, c}, nil
}

// Verify first authenticates separate root policy/state and the exact outcome
// envelope, then parses its Statement. Independent CI/target/subject/terminal
// matching and actual nested Witness/body/freshness checks follow. A valid
// reconciled_absent result always has CISuccess=false and grants no effect retry.
func (s *Service) Verify(ctx context.Context, e Expected, envelope []byte) (Result, error) {
	if s == nil || ctx.Err() != nil || !prep.ValidExpected(e) || len(envelope) == 0 || len(envelope) > 2<<20 {
		return Result{}, ErrVerification
	}
	e.Context = intake.CopyContext(e.Context)
	e.Work.Template = slices.Clone(e.Work.Template)
	c := s.config
	a, err := s.ports.Authority.VerifyAuthority(ctx, slices.Clone(c.AuthorityEnvelope), c.Authority)
	if err != nil || !a.ValidAt(c.Authority, c.Scope, e.Context.Expected.ControlDomainID, c.AsOf) {
		return Result{}, ErrVerification
	}
	w, err := s.ports.WitnessAuthority.VerifyTrust(ctx, slices.Clone(c.WitnessBundle), c.WitnessBundleDigest, slices.Clone(c.WitnessState.RootPublicKey))
	if err != nil || w.NotBefore.Before(c.WitnessState.RootNotBefore) || w.NotAfter.After(c.WitnessState.RootNotAfter) {
		return Result{}, ErrVerification
	}
	os, err := s.ports.States.VerifyState(ctx, slices.Clone(c.OutcomeStateEnvelope), c.OutcomeState)
	if err != nil || !os.valid(c.OutcomeState, c.Scope, c.AsOf, c.MaxSnapshotAgeMilliseconds) || os.Epoch != a.Policy.Epoch || os.KeyID != a.Policy.KeyID || os.KeyDigest != a.Policy.PublicKeyDigest || os.BundleDigest != a.BundleDigest {
		return Result{}, ErrVerification
	}
	ws, err := s.ports.States.VerifyState(ctx, slices.Clone(c.WitnessStateEnvelope), c.WitnessState)
	if err != nil || !ws.valid(c.WitnessState, c.Scope, c.AsOf, c.MaxSnapshotAgeMilliseconds) || ws.Epoch != w.Epoch || ws.KeyID != w.KeyID || ws.KeyDigest != w.KeyDigest || ws.BundleDigest != w.BundleDigest {
		return Result{}, ErrVerification
	}
	material, err := s.ports.Envelope.AuthenticateEnvelope(ctx, a, slices.Clone(envelope))
	if err != nil || material.PayloadType != freeze.PayloadType || len(material.Payload) == 0 || len(material.Payload) > freeze.MaxPayloadBytes || !digest.MatchString(material.PayloadDigest) || !digest.MatchString(material.SigningInputDigest) || !digest.MatchString(material.EnvelopeDigest) {
		return Result{}, ErrVerification
	}
	d, err := s.ports.Document.DecodeOutcome(slices.Clone(material.Payload))
	if err != nil || !s.claims(e, d, a) {
		return Result{}, ErrVerification
	}
	until, err := s.proof(ctx, e, d.Predicate, w)
	if err != nil || ctx.Err() != nil {
		return Result{}, ErrVerification
	}
	for _, bound := range []time.Time{a.Policy.NotAfter, c.Authority.RootNotAfter, os.NotAfter, ws.NotAfter, os.IssuedAt.Add(time.Duration(c.MaxSnapshotAgeMilliseconds) * time.Millisecond), ws.IssuedAt.Add(time.Duration(c.MaxSnapshotAgeMilliseconds) * time.Millisecond), c.OutcomeState.RootNotAfter, c.WitnessState.RootNotAfter} {
		if bound.Before(until) {
			until = bound
		}
	}
	return Result{AsOf: c.AsOf.UTC(), EvidenceReceivedAt: d.Predicate.Witness.ReceivedAt.UTC(), ValidUntil: until.UTC(), Verdict: "reconciled_absent", ObservedState: "currently_absent", EffectHistory: "unknown", CISuccess: false,
		Identity: d.Predicate.Identity, PayloadDigest: material.PayloadDigest, EnvelopeDigest: material.EnvelopeDigest,
		OutcomeEpoch: os.Epoch, WitnessEpoch: ws.Epoch, OutcomeSnapshotID: os.SnapshotID, WitnessSnapshotID: ws.SnapshotID,
		OutcomeSnapshotRevision: os.Revision, WitnessSnapshotRevision: ws.Revision, OutcomeSnapshotDigest: c.OutcomeState.EnvelopeDigest, WitnessSnapshotDigest: c.WitnessState.EnvelopeDigest}, nil
}

func (s *Service) claims(e Expected, d Document, a freeze.Authority) bool {
	p, w, c, scope := d.Predicate, e.Work, e.Context.Expected, s.config.Scope
	p.Request.Intent.Template = slices.Clone(p.Desired.Template)
	return d.Type == "https://in-toto.io/Statement/v1" && d.PredicateType == freeze.PredicateType && len(d.Subject) == 1 && d.Subject[0].Name == "oci-artifact" && d.Subject[0].Digest.SHA256 == strings.TrimPrefix(c.ArtifactDigest, "sha256:") &&
		p.Verdict == "reconciled_absent" && p.ObservedState == "currently_absent" && p.EffectHistory == "unknown" && intake.SameContext(e.Context, p.Request) &&
		p.Identity == (Identity{w.StoreID, w.OperationID, w.EffectID, w.AttemptID, e.PlanID, e.PlanDigest}) &&
		p.Target == (Target{scope.ClusterID, c.ClusterIdentity, w.ResourceID, scope.Namespace, scope.Deployment, scope.Container, scope.EndpointDigest, scope.LeafSPKIDigest, "absent"}) &&
		c.Namespace == scope.Namespace && c.DeploymentName == scope.Deployment && c.Container == scope.Container &&
		p.Desired.Profile == executor.TemplateBytesV1 && p.Desired.TemplateDigest == w.TemplateDigest && slices.Equal(p.Desired.Template, w.Template) && p.Desired.OwnerAnnotation == w.OwnerAnnotation && p.Desired.OwnerRef == w.OwnerRef &&
		p.OperationVersion == e.OperationVersion && sameAuthority(p.OutcomeAuthority, a) && slices.Equal(p.AuthorityEnvelope, s.config.AuthorityEnvelope) &&
		!p.IssuedAt.IsZero() && !p.IssuedAt.Before(p.Terminal.FinalizedAt) && !p.IssuedAt.Before(a.Policy.IssuedAt) && !p.IssuedAt.Before(a.Policy.NotBefore) && p.IssuedAt.Before(a.Policy.NotAfter) && !p.IssuedAt.After(s.config.AsOf)
}

func (s *Service) proof(ctx context.Context, e Expected, p Claims, trust obs.Trust) (time.Time, error) {
	f, b, c, proof := p.Terminal, p.Terminal.Binding, p.Terminal.Conditions, p.Witness
	if !uuid.MatchString(f.SelectionID) || !uuid.MatchString(f.VerificationID) || f.CommandID != e.FinalizationID || f.State != "reconciled_absent" || f.Version != e.AttemptVersion || f.SelectionID != b.SelectionID || f.VerificationID != b.VerificationID ||
		f.SelectionVersion < 1 || f.SelectionVersion != c.SelectionVersion || c.AttemptState != "verifying" || c.AttemptVersion < 0 || c.AttemptVersion == math.MaxInt64 || c.AttemptVersion+1 != f.Version || c.OperationVersion < 0 || c.OperationVersion >= p.OperationVersion || c.FenceEpoch < 1 ||
		proof.PayloadType != obs.PayloadType || proof.MaxAgeMilliseconds < 1 || proof.MaxAgeMilliseconds > s.config.MaxEvidenceAgeMilliseconds || b.Round < 1 {
		return time.Time{}, ErrVerification
	}
	signed := obs.Signed{Payload: slices.Clone(proof.Payload), Envelope: slices.Clone(proof.Envelope), PayloadDigest: b.PayloadDigest, SignatureDigest: b.SignatureDigest}
	m, err := s.ports.Witness.Verify(ctx, signed, trust)
	if err != nil || m.Snapshot.Presence != "absent" || !m.Challenge.ExpiresAt.Equal(proof.ChallengeExpiresAt) {
		return time.Time{}, ErrVerification
	}
	// These are assertions from the authenticated outer payload and key state,
	// not a newly fabricated primary read. Match.Assess re-verifies the SAME
	// nested bytes, target/body and receipt window at external AsOf, without I/O.
	stored := obs.Stored{Signed: signed, Receipt: obs.Receipt{VerificationID: f.VerificationID, ReceivedAt: proof.ReceivedAt}, Verdict: "currently_absent", Presence: m.Snapshot.Presence, UID: m.Snapshot.UID, ResourceVersion: m.Snapshot.ResourceVersion, ActualDigest: m.Snapshot.ResponseDigest,
		Context: obs.Context{Challenge: m.Challenge, DatabaseNow: s.config.AsOf, RequestState: "answered", BundleDigest: trust.BundleDigest, KeyID: trust.KeyID, KeyDigest: trust.KeyDigest, KeyStatus: "active", CurrentTrustEpoch: trust.Epoch, MaxAgeMilliseconds: proof.MaxAgeMilliseconds}}
	result, err := match.Assess(ctx, e.Work, match.Current{Round: b.Round, RequestID: b.RequestID, Stored: stored, ResponseBody: slices.Clone(proof.ResponseBody)}, s.config.Scope, trust, s.ports.Witness, s.ports.Projection)
	if err != nil || result.DesiredState != "currently_absent" || result.Incarnation != "absent" || result.EffectHistory != "unknown" {
		return time.Time{}, ErrVerification
	}
	until := m.Challenge.ExpiresAt
	for _, bound := range []time.Time{trust.NotAfter, proof.ReceivedAt.Add(time.Duration(proof.MaxAgeMilliseconds) * time.Millisecond)} {
		if bound.Before(until) {
			until = bound
		}
	}
	w := e.Work
	want := selection.Binding{SelectionID: f.SelectionID, Kind: selection.Kind, Profile: match.Profile, StoreID: w.StoreID, OperationID: w.OperationID, EffectID: w.EffectID, AttemptID: w.AttemptID, ResourceID: w.ResourceID, TargetDigest: w.TargetDigest, TemplateDigest: w.TemplateDigest, Round: result.Round, RequestID: result.RequestID, VerificationID: result.VerificationID, PayloadDigest: result.PayloadDigest, SignatureDigest: signed.SignatureDigest, ResponseDigest: result.ResponseDigest, KeyID: trust.KeyID, KeyDigest: trust.KeyDigest, BundleDigest: trust.BundleDigest, TrustEpoch: trust.Epoch, ValidUntil: until}
	if b != want || f.FinalizedAt.IsZero() || f.FinalizedAt.Before(proof.ReceivedAt) || !f.FinalizedAt.Before(until) || s.config.AsOf.Before(f.FinalizedAt) || !s.config.AsOf.Before(until) {
		return time.Time{}, ErrVerification
	}
	return until, nil
}

func sameAuthority(a, b freeze.Authority) bool {
	x, y := a.Policy, b.Policy
	return a.BundleDigest == b.BundleDigest && a.RootKeyDigest == b.RootKeyDigest && x.Scope == y.Scope && x.Epoch == y.Epoch && x.Revision == y.Revision && slices.Equal(x.PublicKeySPKI, y.PublicKeySPKI) && x.IssuedAt.Equal(y.IssuedAt) && x.NotBefore.Equal(y.NotBefore) && x.NotAfter.Equal(y.NotAfter) &&
		[...]string{x.Version, x.AuthorityID, x.ControlDomainID, x.ScopeID, x.Purpose, x.Status, x.KeyID, x.KeyRef, x.Algorithm, x.PublicKeyDigest, x.PredicateType} ==
			[...]string{y.Version, y.AuthorityID, y.ControlDomainID, y.ScopeID, y.Purpose, y.Status, y.KeyID, y.KeyRef, y.Algorithm, y.PublicKeyDigest, y.PredicateType}
}
