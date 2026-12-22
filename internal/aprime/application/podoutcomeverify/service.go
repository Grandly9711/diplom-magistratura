package podoutcomeverify

import (
	"context"
	"math"
	"regexp"
	"slices"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	shared "pipeline-tool/internal/aprime/application/outcomeverify"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	final "pipeline-tool/internal/aprime/application/podfinalization"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	selection "pipeline-tool/internal/aprime/application/podselection"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

var id = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var digest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

func outcomeAuthority(a freeze.Authority, c Config, e Expected) bool {
	return outcome.ValidAuthority(a, c.Trust.Authority, c.QualificationExpected.Spec, e.Context.Expected.ControlDomainID, c.Trust.AsOf) && a.Policy.Scope == c.Trust.Scope
}

// Service keeps detached public provisioning. Every verification authenticates
// all bytes anew; no previously favorable status flag becomes a use capability.
type Service struct {
	p Ports
	c Config
}

// CopyConfig detaches public buffers for consumers composing current checks.
// It changes no pins, assessment time, status or signed byte representation.
func CopyConfig(c Config) Config {
	c.Trust.Authority.RootPublicKey = slices.Clone(c.Trust.Authority.RootPublicKey)
	c.Trust.OutcomeState.RootPublicKey = slices.Clone(c.Trust.OutcomeState.RootPublicKey)
	c.Trust.WitnessState.RootPublicKey = slices.Clone(c.Trust.WitnessState.RootPublicKey)
	c.Trust.AuthorityEnvelope = slices.Clone(c.Trust.AuthorityEnvelope)
	c.Trust.WitnessBundle = slices.Clone(c.Trust.WitnessBundle)
	c.Trust.OutcomeStateEnvelope = slices.Clone(c.Trust.OutcomeStateEnvelope)
	c.Trust.WitnessStateEnvelope = slices.Clone(c.Trust.WitnessStateEnvelope)
	c.QualificationAnchor.PublicKey = slices.Clone(c.QualificationAnchor.PublicKey)
	return c
}

// New fixes offline-only capabilities and independent purpose/root/scope pins
// without I/O. Actual signatures, floors, key correspondence and time recheck at
// every Verify. The platform root is separate from both outcome and Witness roots.
func New(p Ports, c Config) (*Service, error) {
	t := c.Trust
	if p.Authority == nil || p.WitnessAuthority == nil || p.States == nil || p.Envelope == nil || p.Document == nil || p.Witness == nil || p.Digester == nil || p.Projection == nil || p.Qualification == nil ||
		t.AsOf.IsZero() || t.MaxSnapshotAgeMilliseconds < 1 || t.MaxSnapshotAgeMilliseconds > 86400000 || t.MaxEvidenceAgeMilliseconds < 1 || t.MaxEvidenceAgeMilliseconds > 60000 ||
		t.OutcomeState.Purpose != freeze.Purpose || t.WitnessState.Purpose != "observation_witness" || t.OutcomeState.ScopeID != t.Authority.ScopeID || t.WitnessState.ScopeID != t.Authority.ScopeID ||
		t.OutcomeState.ControlDomainID != t.Authority.ControlDomainID || t.WitnessState.ControlDomainID != t.Authority.ControlDomainID || t.OutcomeState.RootKeyDigest != t.Authority.RootKeyDigest || !slices.Equal(t.OutcomeState.RootPublicKey, t.Authority.RootPublicKey) ||
		len(t.Authority.RootPublicKey) != 32 || len(t.WitnessState.RootPublicKey) != 32 || slices.Equal(t.Authority.RootPublicKey, t.WitnessState.RootPublicKey) || !digest.MatchString(t.WitnessBundleDigest) ||
		len(c.QualificationAnchor.PublicKey) != 32 || slices.Equal(c.QualificationAnchor.PublicKey, t.Authority.RootPublicKey) || slices.Equal(c.QualificationAnchor.PublicKey, t.WitnessState.RootPublicKey) ||
		c.QualificationExpected.ControlDomainID != t.Authority.ControlDomainID || c.QualificationExpected.SeparateKeys.Outcome != t.Authority.RootKeyDigest {
		return nil, ErrVerification
	}
	for _, raw := range [][]byte{t.AuthorityEnvelope, t.WitnessBundle, t.OutcomeStateEnvelope, t.WitnessStateEnvelope} {
		if len(raw) == 0 || len(raw) > 16384 {
			return nil, ErrVerification
		}
	}
	return &Service{p, CopyConfig(c)}, nil
}

// Verify authenticates roots/states and the exact outer PAE BEFORE decoding its
// Statement. It independently compares CI/plan/target and verifies Witness and
// qualification signatures/projection at AsOf. Zero result on any failure.
func (s *Service) Verify(ctx context.Context, e Expected, envelope []byte) (Result, error) {
	if s == nil || ctx.Err() != nil || len(envelope) == 0 || len(envelope) > 2<<20 {
		return Result{}, ErrVerification
	}
	e.Context = intake.CopyContext(e.Context)
	e.Pod.Work.Template = slices.Clone(e.Pod.Work.Template)
	c := s.c
	t := c.Trust
	a, err := s.p.Authority.VerifyAuthority(ctx, slices.Clone(t.AuthorityEnvelope), t.Authority)
	if err != nil || !outcomeAuthority(a, c, e) {
		return Result{}, ErrVerification
	}
	w, err := s.p.WitnessAuthority.VerifyTrust(ctx, slices.Clone(t.WitnessBundle), t.WitnessBundleDigest, slices.Clone(t.WitnessState.RootPublicKey))
	if err != nil || w.NotBefore.Before(t.WitnessState.RootNotBefore) || w.NotAfter.After(t.WitnessState.RootNotAfter) || w.KeyDigest != c.QualificationExpected.SeparateKeys.Witness {
		return Result{}, ErrVerification
	}
	os, err := s.p.States.VerifyState(ctx, slices.Clone(t.OutcomeStateEnvelope), t.OutcomeState)
	if err != nil || !os.ValidAt(t.OutcomeState, t.Scope, t.AsOf, t.MaxSnapshotAgeMilliseconds) || os.Epoch != a.Policy.Epoch || os.KeyID != a.Policy.KeyID || os.KeyDigest != a.Policy.PublicKeyDigest || os.BundleDigest != a.BundleDigest {
		return Result{}, ErrVerification
	}
	ws, err := s.p.States.VerifyState(ctx, slices.Clone(t.WitnessStateEnvelope), t.WitnessState)
	if err != nil || !ws.ValidAt(t.WitnessState, t.Scope, t.AsOf, t.MaxSnapshotAgeMilliseconds) || ws.Epoch != w.Epoch || ws.KeyID != w.KeyID || ws.KeyDigest != w.KeyDigest || ws.BundleDigest != w.BundleDigest {
		return Result{}, ErrVerification
	}
	material, err := s.p.Envelope.AuthenticateEnvelope(ctx, a, slices.Clone(envelope))
	if err != nil || material.PayloadType != freeze.PayloadType || len(material.Payload) == 0 || len(material.Payload) > freeze.MaxPayloadBytes || !digest.MatchString(material.PayloadDigest) || !digest.MatchString(material.SigningInputDigest) || !digest.MatchString(material.EnvelopeDigest) {
		return Result{}, ErrVerification
	}
	d, err := s.p.Document.DecodePodOutcome(slices.Clone(material.Payload))
	if err != nil || !s.claims(e, d, a) {
		return Result{}, ErrVerification
	}
	checked, until, err := s.proof(ctx, e, d.Predicate, w)
	if err != nil || ctx.Err() != nil {
		return Result{}, ErrVerification
	}
	for _, bound := range []time.Time{a.Policy.NotAfter, t.Authority.RootNotAfter, os.NotAfter, ws.NotAfter, os.IssuedAt.Add(time.Duration(t.MaxSnapshotAgeMilliseconds) * time.Millisecond), ws.IssuedAt.Add(time.Duration(t.MaxSnapshotAgeMilliseconds) * time.Millisecond), t.OutcomeState.RootNotAfter, t.WitnessState.RootNotAfter, c.QualificationAnchor.NotAfter} {
		if bound.Before(until) {
			until = bound
		}
	}
	if !t.AsOf.Before(until) {
		return Result{}, ErrVerification
	}
	return Result{AsOf: t.AsOf.UTC(), EvidenceReceivedAt: d.Predicate.Witness.ReceivedAt.UTC(), ValidUntil: until.UTC(), Verdict: "succeeded", ObservedState: "fields_match", EffectHistory: "unknown", Ownership: "unbound", CISuccess: true, CurrentTrust: false, Identity: d.Predicate.Identity, PayloadDigest: material.PayloadDigest, EnvelopeDigest: material.EnvelopeDigest, OutcomeEpoch: os.Epoch, WitnessEpoch: ws.Epoch, OutcomeSnapshotID: os.SnapshotID, WitnessSnapshotID: ws.SnapshotID, OutcomeSnapshotRevision: os.Revision, WitnessSnapshotRevision: ws.Revision, OutcomeSnapshotDigest: t.OutcomeState.EnvelopeDigest, WitnessSnapshotDigest: t.WitnessState.EnvelopeDigest, Head: e.Pod.Head, Qualification: e.Pod.Qualification, DeploymentUID: checked.DeploymentUID, ReplicaSetUID: checked.ReplicaSetUID, PodUID: checked.PodUID, ImageID: checked.ImageID}, nil
}

func (s *Service) claims(e Expected, d Document, a freeze.Authority) bool {
	p, w, c, scope := d.Predicate, e.Pod.Work, e.Context.Expected, s.c.Trust.Scope
	p.Request.Intent.Template = slices.Clone(p.Desired.Template)
	return d.Type == "https://in-toto.io/Statement/v1" && d.PredicateType == "https://example.invalid/aprime/verified-outcome/present-pod/v2" && len(d.Subject) == 1 && d.Subject[0].Name == "oci-artifact" && d.Subject[0].Digest.SHA256 == strings.TrimPrefix(c.ArtifactDigest, "sha256:") &&
		p.Verdict == "succeeded" && p.ObservedState == "fields_match" && p.EffectHistory == "unknown" && p.Ownership == "unbound" && intake.SameContext(e.Context, p.Request) &&
		p.Identity == (shared.Identity{StoreID: w.StoreID, OperationID: w.OperationID, EffectID: w.EffectID, AttemptID: w.AttemptID, PlanID: e.PlanID, PlanDigest: e.PlanDigest}) &&
		p.Target == (shared.Target{ClusterID: scope.ClusterID, ClusterIdentity: c.ClusterIdentity, ResourceID: w.ResourceID, Namespace: scope.Namespace, Deployment: scope.Deployment, Container: scope.Container, EndpointDigest: scope.EndpointDigest, LeafSPKIDigest: scope.LeafSPKIDigest, Presence: "present"}) &&
		c.Namespace == scope.Namespace && c.DeploymentName == scope.Deployment && c.Container == scope.Container && c.ClusterIdentity == s.c.QualificationExpected.Spec.Target.ClusterIdentity &&
		p.Desired.Profile == executor.TemplateBytesV2 && p.Desired.TemplateDigest == w.TemplateDigest && slices.Equal(p.Desired.Template, w.Template) && p.Desired.OwnerAnnotation == w.OwnerAnnotation && p.Desired.OwnerRef == w.OwnerRef &&
		p.OperationVersion == e.OperationVersion && sameAuthority(p.OutcomeAuthority, a) && slices.Equal(p.AuthorityEnvelope, s.c.Trust.AuthorityEnvelope) &&
		!p.IssuedAt.IsZero() && !p.IssuedAt.Before(p.Terminal.FinalizedAt) && !p.IssuedAt.Before(a.Policy.IssuedAt) && !p.IssuedAt.Before(a.Policy.NotBefore) && p.IssuedAt.Before(a.Policy.NotAfter) && !p.IssuedAt.After(s.c.Trust.AsOf)
}

// atClock provides one fixed assessment instant to platform qualification. Rebuilding a
// historical outcome can therefore apply the validity rules at its selected time instead
// of sampling the workstation clock during verification.
type atClock struct{ at time.Time }

// Now returns the instant chosen by the calling verifier for this assessment. Every
// qualification check using this clock sees the same time.
func (c atClock) Now(context.Context) (time.Time, error) { return c.at, nil }

// pointAssessor adapts the Pod witness verifier to selection replay. It carries the
// enrolled witness trust, target scope and verified platform qualification for the
// current evaluation of the saved observation.
type pointAssessor struct {
	service       *Service
	trust         obs.Trust
	qualification q.Verified
}

// Assess passes the expected Pod and stored observation to the point-in-time assessment
// with the verifier's scope, witness key, projection and qualification. Selection can
// then check the resulting binding against the saved one.
func (a pointAssessor) Assess(ctx context.Context, e pod.Expected, stored pod.Stored) (pod.Assessment, error) {
	return pod.AssessAt(ctx, e, stored, a.service.c.Trust.Scope, a.trust, a.service.p.Witness, a.service.p.Projection, a.qualification)
}

func (s *Service) proof(ctx context.Context, e Expected, p Claims, trust obs.Trust) (pod.Result, time.Time, error) {
	f, b, c, w := p.Terminal, p.Terminal.Binding, p.Terminal.Conditions, p.Witness
	now := s.c.Trust.AsOf
	f.Context.Intent.Template = slices.Clone(p.Desired.Template)
	if !final.ValidExpected(final.Expected{CommandID: e.FinalizationID, SelectionID: f.SelectionID, PlanID: e.PlanID, PlanDigest: e.PlanDigest, Context: e.Context, Pod: e.Pod}) ||
		e.AttemptVersion < 1 || e.OperationVersion < 1 || !id.MatchString(f.SelectionID) || !id.MatchString(f.VerificationID) || f.CommandID != e.FinalizationID || f.State != "succeeded" || f.OperationState != "succeeded" || f.Version != e.AttemptVersion || f.OperationVersion > e.OperationVersion || f.OperationVersion <= c.OperationVersion ||
		f.PlanID != e.PlanID || f.PlanDigest != e.PlanDigest || f.TemplateDigest != e.Pod.Work.TemplateDigest || !intake.SameContext(f.Context, e.Context) || f.SelectionID != b.SelectionID || f.VerificationID != b.VerificationID ||
		f.SelectionVersion < 1 || f.SelectionVersion != c.SelectionVersion || c.AttemptState != "verifying" || c.AttemptVersion < 0 || c.AttemptVersion == math.MaxInt64 || c.AttemptVersion+1 != f.Version || c.OperationVersion < 0 || c.FenceEpoch < 1 ||
		w.PayloadType != pod.PayloadType || w.MaxAgeMilliseconds < 1 || w.MaxAgeMilliseconds > s.c.Trust.MaxEvidenceAgeMilliseconds || len(p.QualificationEnvelope) == 0 || len(p.QualificationEnvelope) > q.MaxEnvelopeBytes || e.Pod.Qualification != s.c.QualificationExpected.Binding {
		return pod.Result{}, time.Time{}, ErrVerification
	}
	signed := pod.Signed{Payload: slices.Clone(w.Payload), Envelope: slices.Clone(w.Envelope), PayloadDigest: b.PayloadDigest}
	m, err := s.p.Witness.Verify(ctx, signed, trust)
	if err != nil || !m.Challenge.Identity.ExpiresAt.Equal(w.ChallengeExpiresAt) {
		return pod.Result{}, time.Time{}, ErrVerification
	}
	qualifier, err := q.New(s.p.Qualification, atClock{now})
	if err != nil {
		return pod.Result{}, time.Time{}, ErrVerification
	}
	qualified, err := qualifier.Verify(ctx, slices.Clone(p.QualificationEnvelope), s.c.QualificationExpected, s.c.QualificationAnchor)
	if err != nil {
		return pod.Result{}, time.Time{}, ErrVerification
	}
	// These context fields are authenticated outer assertions and pinned state,
	// not newly read primary metadata. AssessAt explicitly grants no latestness.
	stored := pod.Stored{Context: pod.Context{Challenge: m.Challenge, DatabaseNow: now, RequestState: "answered", ContactCount: pod.Contacts, BundleDigest: trust.BundleDigest, KeyID: trust.KeyID, KeyDigest: trust.KeyDigest, KeyStatus: "active", CurrentTrustEpoch: trust.Epoch, MaxAgeMilliseconds: w.MaxAgeMilliseconds}, Signed: signed, Receipt: pod.Receipt{VerificationID: f.VerificationID, ReceivedAt: w.ReceivedAt}}
	conditions := c
	conditions.SelectionVersion = f.SelectionVersion
	assessor := pointAssessor{s, trust, qualified}
	want, err := selection.Assess(ctx, selection.Expected{SelectionID: f.SelectionID, Pod: e.Pod, Conditions: conditions, ControlDomainID: e.Context.Expected.ControlDomainID, ClusterIdentity: e.Context.Expected.ClusterIdentity}, selection.Snapshot{Current: stored, Conditions: conditions, LeaseUntil: b.ValidUntil}, assessor, s.p.Digester)
	if err != nil || want != b || f.FinalizedAt.IsZero() || f.FinalizedAt.Before(w.ReceivedAt) || !f.FinalizedAt.Before(b.ValidUntil) || now.Before(f.FinalizedAt) || !now.Before(b.ValidUntil) || !p.IssuedAt.Before(b.ValidUntil) || !strings.HasSuffix(b.ImageID, "@"+e.Context.Expected.ArtifactDigest) {
		return pod.Result{}, time.Time{}, ErrVerification
	}
	checked, err := assessor.Assess(ctx, e.Pod, stored)
	if err != nil {
		return pod.Result{}, time.Time{}, ErrVerification
	}
	return checked.Result, b.ValidUntil, nil
}

func sameAuthority(a, b freeze.Authority) bool {
	x, y := a.Policy, b.Policy
	return a.BundleDigest == b.BundleDigest && a.RootKeyDigest == b.RootKeyDigest && x.Scope == y.Scope && x.Epoch == y.Epoch && x.Revision == y.Revision && slices.Equal(x.PublicKeySPKI, y.PublicKeySPKI) && x.IssuedAt.Equal(y.IssuedAt) && x.NotBefore.Equal(y.NotBefore) && x.NotAfter.Equal(y.NotAfter) &&
		[...]string{x.Version, x.AuthorityID, x.ControlDomainID, x.ScopeID, x.Purpose, x.Status, x.KeyID, x.KeyRef, x.Algorithm, x.PublicKeyDigest, x.PredicateType} == [...]string{y.Version, y.AuthorityID, y.ControlDomainID, y.ScopeID, y.Purpose, y.Status, y.KeyID, y.KeyRef, y.Algorithm, y.PublicKeyDigest, y.PredicateType}
}
