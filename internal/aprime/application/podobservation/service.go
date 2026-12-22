// Package podobservation collects and inspects a separately versioned signed
// Deployment/ReplicaSet/Pod read bundle. It grants no ownership, terminal verdict,
// retry or KMS permission. All eight contacts require confirmed one-use charges.
package podobservation

import (
	"context"
	"errors"
	"fmt"
	"regexp"
	"slices"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
	q "pipeline-tool/internal/aprime/application/platformqualification"
)

const (
	// Version and PayloadType separate this bounded present-Pod protocol from
	// the unchanged Deployment-only observation v1 and every terminal profile.
	Version = "aprime-pod-observation/v1"
	// PayloadType identifies the Pod witness protocol in the signed DSSE input.
	// Consumers use it when authenticating the original evidence bytes.
	PayloadType = "application/vnd.aprime.pod-observation.v1+json"
	// Profile identifies the Pod observation profile expected by this service. It
	// selects the contract under which the protected workload fields are assessed.
	Profile = "aprime/deployment-pod-owned-fields/v1"
	// Contacts fixes the number of scoped Kubernetes reads in a complete Pod
	// observation. Each read is charged before it is issued.
	Contacts = 8
	// MaxResponseBytes bounds each captured Kubernetes response before projection of
	// the protected fields. The limit applies separately to each response in the
	// observation bundle.
	MaxResponseBytes = 64 << 10
	// MaxPayloadBytes bounds the serialized Pod witness message accepted by the signer
	// and verifier, including its recorded evidence.
	MaxPayloadBytes = 1 << 20
	// MaxEnvelopeBytes bounds the outer DSSE envelope before its signature and payload
	// can be used by a verifier.
	MaxEnvelopeBytes = 2 << 20
)

// ErrProof returns no trusted result on missing, stale, ambiguous or foreign
// bytes/authority. Unavailable collection never means absence or no effect.
var ErrProof = errors.New("signed Pod observation rejected or unavailable")
var identifier = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Head is an independently retained exact Executor policy reference. The
// external reader must return this active head afresh; a newer revision also
// refuses an older configuration. No observation can publish or enroll a head.
type Head struct {
	ServiceID, IncarnationID, EnrollmentID, PolicyID string
	Revision                                         int64
	Digest                                           string
}

// Expected is authenticated retained work and node/qualification enrollment,
// never derived from candidate observations or database valid labels.
type Expected struct {
	Work          match.Expected
	NodeName      string
	Head          Head
	Qualification q.Binding
}

// Challenge wraps the existing identity DTO in an explicitly different signed
// version; TemplateDigest comes from the immutable admitted body. Its nonce and
// window are DB issued, not supplied by the Witness or its informational clock.
type Challenge struct {
	Identity       obs.Challenge `json:"identity"`
	TemplateDigest string        `json:"templateDigest"`
}

// ObserveSession identifies the separately issued Observe grant and its
// client certificate. This collection pin is compared with trusted bootstrap
// at every step. The signed challenge already binds the route and target.
type ObserveSession struct {
	ID, Digest, CredentialDigest string
}

// Valid checks the pin shape before composition. It grants no authority.
func (p ObserveSession) Valid() bool {
	return identifier.MatchString(p.ID) && hash.MatchString(p.Digest) && hash.MatchString(p.CredentialDigest)
}

// Context is a primary, scoped current snapshot. A collecting request may only
// advance its exact next contact; newer issued rounds block all older answers.
type Context struct {
	Challenge                                 Challenge
	ObserveSession                            ObserveSession
	DatabaseNow                               time.Time
	RequestState                              string
	ContactCount                              int64
	BundleDigest, KeyID, KeyDigest, KeyStatus string
	CurrentTrustEpoch, MaxAgeMilliseconds     int64
	QualificationRef                          string
}

// Bundle owns eight exact successful JSON responses in fixed request order.
// Raw objects stay in the private evidence store; public CLI results are small.
// This is a bounded read interval, not an atomic multi-resource API snapshot.
type Bundle struct {
	Namespace, ServiceAccount, DeploymentBefore, ReplicaSets, Pods, ReplicaSet, Pod, DeploymentAfter []byte
}

// Message is the complete new signed frame. Head/qualification are commitments
// only: consumers independently reload current authority before accepting facts.
type Message struct {
	Version       string    `json:"version"`
	KeyID         string    `json:"keyID"`
	Challenge     Challenge `json:"challenge"`
	Head          Head      `json:"head"`
	Qualification q.Binding `json:"qualification"`
	Responses     Bundle    `json:"responses"`
}

// Signed retains the exact payload/envelope byte pair; signature hints cannot
// select trust. Decoders must verify bytes before interpreting the closed frame.
type Signed struct {
	Payload, Envelope []byte
	PayloadDigest     string
}

// Receipt acknowledges that the witness evidence was admitted by the store.
// VerificationID selects that admission and ReceivedAt is its database timestamp.
// Selection and finalization still need to evaluate the signed evidence for their own
// purposes.
type Receipt struct {
	VerificationID string
	ReceivedAt     time.Time
}

// Stored is the latest issued round's answer with current primary trust/time.
// The database has no cryptographic valid flag for this new protocol.
type Stored struct {
	Context Context
	Signed  Signed
	Receipt Receipt
}

// Authority contains a freshly verified opaque qualification and exact active
// external head. Composition supplies this separate read-only capability.
type Authority struct {
	Head          Head
	Qualification q.Verified
	Reference     string
}

// CurrentAuthority performs fresh confirmed head reads around actual platform
// verification with primary time; cached/local files cannot replace those reads.
type CurrentAuthority interface {
	Current(context.Context) (Authority, error)
}

// Store separates SQL privileges for collection and inspection. Claim/Step/
// Submit return nothing on unconfirmed COMMIT and never retry. Current refuses
// newer pending rounds instead of returning an older favorable proof.
type Store interface {
	Claim(context.Context, string) (Context, error)
	Step(context.Context, string, int64) (Context, error)
	Load(context.Context, string) (Context, error)
	Submit(context.Context, string, Signed) (Receipt, error)
	Current(context.Context, string) (Stored, error)
}

// Reader performs only the fixed eight scoped GETs, calling charge immediately
// before each. It has no mutation, retry, bootstrap or unbounded discovery port.
type Reader interface {
	Read(context.Context, Challenge, func(context.Context, int64) error) (Bundle, error)
}

// Names identifies only the one linked ReplicaSet/Pod from the scoped lists.
// A reader still validates DNS names and keeps every request on its fixed origin.
type Names struct{ ReplicaSet, Pod string }

// Selector rejects foreign/ambiguous list members before the reader follows
// their names. It performs no I/O and supplies no mutation/ownership authority.
type Selector interface {
	Select(Challenge, Bundle) (Names, error)
}

// Signer signs the collector's Pod observation message using the dedicated witness
// identity. It returns the original payload and its envelope so later selection can
// authenticate the same observation bytes.
type Signer interface {
	Sign(context.Context, Message) (Signed, error)
}

// Verifier authenticates a stored Pod observation using externally supplied witness
// trust. The returned message is the input to checks on the challenge, target linkage and
// projection of protected fields.
type Verifier interface {
	Verify(context.Context, Signed, obs.Trust) (Message, error)
}

// Projection checks raw metadata/UID linkage and the closed default-aware
// protected fields. A signed unsafe configuration differs, not succeeds.
type Projection interface {
	Retained(Expected, q.Spec) error
	Compare(Expected, q.Spec, Challenge, Bundle) (Result, error)
}

// Result is factual inspection only. API-reported Running/Ready/UID fields do
// not establish causality, ownership, runtime measurement or future validity.
type Result struct {
	Profile, DesiredState, EffectHistory          string
	DeploymentUID, ReplicaSetUID, PodUID, ImageID string
	RequestID, VerificationID, PayloadDigest      string
	AsOf                                          time.Time
}

// Assessment describes one actually verified supplied snapshot and its earliest
// evidence/key/qualification expiry. It is data, not a recording or terminal
// capability; a transaction consumer must reload and assess under its own locks.
type Assessment struct {
	Result     Result
	ValidUntil time.Time
	CheckedAt  time.Time
	// ControlDomainID and ClusterIdentity come from the actually verified
	// qualification, so a verdict consumer can bind independent CI expectations.
	ControlDomainID, ClusterIdentity string
	// Qualification retains the actual opaque check and exact public envelope
	// for versioned outcome serialization; callers must reverify at each use.
	Qualification q.Verified
}

// Service captures independent trust and ports; nil capabilities refuse. A
// collector additionally requires Reader/Signer, while inspection never uses them.
type Service struct {
	store          Store
	authority      CurrentAuthority
	verifier       Verifier
	projection     Projection
	reader         Reader
	observeSession ObserveSession
	signer         Signer
	scope          obs.Scope
	trust          obs.Trust
}

// New creates a one-shot collector/inspector without I/O. Witness keys are
// detached; every operation rechecks actual current primary context/authority.
func New(store Store, authority CurrentAuthority, verifier Verifier, projection Projection, reader Reader, signer Signer, scope obs.Scope, trust obs.Trust) (*Service, error) {
	if store == nil || authority == nil || verifier == nil || projection == nil {
		return nil, ErrProof
	}
	trust.PublicKey = slices.Clone(trust.PublicKey)
	return &Service{store: store, authority: authority, verifier: verifier, projection: projection, reader: reader, signer: signer, scope: scope, trust: trust}, nil
}

// NewPinnedCollector checks the independently enrolled Observe session at
// every collection step. A missing or foreign pin yields no further contact.
func NewPinnedCollector(store Store, authority CurrentAuthority, verifier Verifier, projection Projection, reader Reader, signer Signer, scope obs.Scope, trust obs.Trust, session ObserveSession) (*Service, error) {
	if reader == nil || signer == nil || !session.Valid() {
		return nil, ErrProof
	}
	service, err := New(store, authority, verifier, projection, reader, signer, scope, trust)
	if err != nil {
		return nil, err
	}
	service.observeSession = session
	return service, nil
}

// Collect claims exactly once, charges each attempted read conservatively, then
// signs/admit facts after renewed current checks. Failures leave charges/pending
// state and never resume a nonce, retry HTTP or manufacture an absence proof.
func (s *Service) Collect(ctx context.Context, e Expected, requestID string) (Receipt, error) {
	if s == nil || s.reader == nil || s.signer == nil || !identifier.MatchString(requestID) {
		return Receipt{}, ErrProof
	}
	e.Work.Template = slices.Clone(e.Work.Template)
	info, err := s.store.Claim(ctx, requestID)
	if err != nil {
		return Receipt{}, stage("claim")
	}
	a, err := s.validate(ctx, e, info)
	if err != nil || info.RequestState != "collecting" || info.ContactCount != 0 {
		return Receipt{}, stage("initial context")
	}
	challenge := info.Challenge
	bundle, err := s.reader.Read(ctx, challenge, func(ctx context.Context, ordinal int64) error {
		current, err := s.store.Step(ctx, requestID, ordinal)
		if err != nil {
			return ErrProof
		}
		if _, err = s.validate(ctx, e, current); err != nil || current.Challenge != challenge || current.ContactCount != ordinal || current.RequestState != "collecting" {
			return ErrProof
		}
		return nil
	})
	if err != nil {
		return Receipt{}, stage("read")
	}
	info, err = s.store.Load(ctx, requestID)
	if err != nil {
		return Receipt{}, stage("post-read context")
	}
	a, err = s.validate(ctx, e, info)
	if err != nil || info.Challenge != challenge || info.ContactCount != Contacts || info.RequestState != "collecting" {
		return Receipt{}, ErrProof
	}
	if _, err = s.projection.Compare(e, a.Qualification.Spec(), challenge, bundle); err != nil {
		return Receipt{}, stage("projection")
	}
	signed, err := s.signer.Sign(ctx, Message{Version, s.trust.KeyID, challenge, e.Head, e.Qualification, clone(bundle)})
	if err != nil || len(signed.Payload) == 0 || len(signed.Payload) > MaxPayloadBytes || len(signed.Envelope) == 0 || len(signed.Envelope) > MaxEnvelopeBytes || !hash.MatchString(signed.PayloadDigest) {
		return Receipt{}, ErrProof
	}
	// Independently decode/verify even a configured signer before admission.
	m, err := s.verifier.Verify(ctx, signed, s.trust)
	if err != nil || m.Version != Version || m.KeyID != s.trust.KeyID || m.Challenge != challenge || m.Head != e.Head || m.Qualification != e.Qualification || !same(m.Responses, bundle) {
		return Receipt{}, ErrProof
	}
	info, err = s.store.Load(ctx, requestID)
	if err != nil {
		return Receipt{}, ErrProof
	}
	if _, err = s.validate(ctx, e, info); err != nil || info.Challenge != challenge || info.ContactCount != Contacts || info.RequestState != "collecting" {
		return Receipt{}, ErrProof
	}
	receipt, err := s.store.Submit(ctx, requestID, signed)
	if err != nil || !identifier.MatchString(receipt.VerificationID) || receipt.ReceivedAt.Before(challenge.Identity.IssuedAt) || !receipt.ReceivedAt.Before(challenge.Identity.ExpiresAt) {
		return Receipt{}, ErrProof
	}
	return receipt, nil
}

// stage identifies a fixed protocol phase without including raw bytes, keys,
// SQL details or file paths. No diagnostic changes the fail-closed result.
func stage(name string) error { return fmt.Errorf("Pod observation %s: %w", name, ErrProof) }

// Inspect authenticates only the latest exact answer against current trust and
// independent head/qualification. Its result grants no future-use capability.
func (s *Service) Inspect(ctx context.Context, e Expected) (Result, error) {
	if s == nil {
		return Result{}, ErrProof
	}
	e.Work.Template = slices.Clone(e.Work.Template)
	stored, err := s.store.Current(ctx, e.Work.AttemptID)
	if err != nil {
		return Result{}, ErrProof
	}
	assessed, err := s.Assess(ctx, e, stored)
	if err != nil {
		return Result{}, ErrProof
	}
	i, r := stored.Context, stored.Receipt
	// Re-read current primary state after expensive crypto/projection; an issued
	// newer round, revocation, expiry or uncertain COMMIT must withhold this result.
	latest, err := s.store.Current(ctx, e.Work.AttemptID)
	if err != nil || latest.Context.Challenge != i.Challenge || latest.Receipt != r || latest.Signed.PayloadDigest != stored.Signed.PayloadDigest {
		return Result{}, ErrProof
	}
	finalAuthority, err := s.validate(ctx, e, latest.Context)
	if err != nil || latest.Context.RequestState != "answered" || latest.Context.ContactCount != Contacts || latest.Context.DatabaseNow.Before(i.DatabaseNow) || !finalAuthority.Qualification.CheckedAt().Before(assessed.ValidUntil) {
		return Result{}, ErrProof
	}
	result := assessed.Result
	result.AsOf = latest.Context.DatabaseNow
	return result, nil
}

// Assess verifies exact new-frame bytes, projection and freshly read authority
// for a coherent snapshot supplied by a transaction consumer. It does not load
// the store or assert latestness by itself; Inspect and recording ledgers own
// those locks/reads. A saved assessment grants no future use permission.
func (s *Service) Assess(ctx context.Context, e Expected, stored Stored) (Assessment, error) {
	if s == nil {
		return Assessment{}, ErrProof
	}
	e.Work.Template = slices.Clone(e.Work.Template)
	a, err := s.validate(ctx, e, stored.Context)
	i, r := stored.Context, stored.Receipt
	if err != nil || i.RequestState != "answered" || i.ContactCount != Contacts || !identifier.MatchString(r.VerificationID) || r.ReceivedAt.Before(i.Challenge.Identity.IssuedAt) || !r.ReceivedAt.Before(i.Challenge.Identity.ExpiresAt) || i.DatabaseNow.Before(r.ReceivedAt) || i.MaxAgeMilliseconds <= 0 || !i.DatabaseNow.Before(r.ReceivedAt.Add(time.Duration(i.MaxAgeMilliseconds)*time.Millisecond)) {
		return Assessment{}, ErrProof
	}
	m, err := s.verifier.Verify(ctx, stored.Signed, s.trust)
	if err != nil || m.Version != Version || m.KeyID != s.trust.KeyID || m.Challenge != i.Challenge || m.Head != e.Head || m.Qualification != e.Qualification {
		return Assessment{}, ErrProof
	}
	result, err := s.projection.Compare(e, a.Qualification.Spec(), m.Challenge, clone(m.Responses))
	if err != nil || ctx.Err() != nil {
		return Assessment{}, ErrProof
	}
	until := i.Challenge.Identity.ExpiresAt
	for _, bound := range []time.Time{s.trust.NotAfter, r.ReceivedAt.Add(time.Duration(i.MaxAgeMilliseconds) * time.Millisecond), a.Qualification.ValidUntil()} {
		if bound.Before(until) {
			until = bound
		}
	}
	if !a.Qualification.CheckedAt().Before(until) {
		return Assessment{}, ErrProof
	}
	result.Profile, result.EffectHistory = Profile, "unknown"
	result.RequestID, result.VerificationID, result.PayloadDigest, result.AsOf = i.Challenge.Identity.RequestID, r.VerificationID, stored.Signed.PayloadDigest, i.DatabaseNow
	return Assessment{Result: result, ValidUntil: until.UTC(), CheckedAt: a.Qualification.CheckedAt(), ControlDomainID: a.Qualification.ControlDomainID(), ClusterIdentity: a.Qualification.Spec().Target.ClusterIdentity, Qualification: a.Qualification}, nil
}

func (s *Service) validate(ctx context.Context, e Expected, i Context) (Authority, error) {
	if s.reader != nil && i.ObserveSession != s.observeSession {
		return Authority{}, ErrProof
	}
	if ctx.Err() != nil || !identifier.MatchString(e.Work.AttemptID) || !hash.MatchString(e.Work.TemplateDigest) || e.NodeName == "" || e.Head.PolicyID != "policy:"+e.Work.AttemptID || e.Head.Revision < 1 || !hash.MatchString(e.Head.Digest) {
		return Authority{}, ErrProof
	}
	for _, id := range []string{e.Work.StoreID, e.Work.OperationID, e.Work.EffectID, e.Work.ResourceID, e.Head.ServiceID, e.Head.IncarnationID, e.Head.EnrollmentID, s.scope.ClusterID, s.trust.KeyID} {
		if !identifier.MatchString(id) {
			return Authority{}, ErrProof
		}
	}
	if e.Work.TargetDigest == "" || len(e.Work.TargetDigest) > 4096 || i.MaxAgeMilliseconds < 1 || i.MaxAgeMilliseconds > 60000 {
		return Authority{}, ErrProof
	}
	c, w, t := i.Challenge.Identity, e.Work, s.trust
	if c.Version != Version || c.StoreID != s.scope.StoreID || c.ClusterID != s.scope.ClusterID || c.Namespace != s.scope.Namespace || c.Name != s.scope.Deployment || c.Container != s.scope.Container || c.EndpointDigest != s.scope.EndpointDigest || c.LeafSPKIDigest != s.scope.LeafSPKIDigest || c.APIGroup != "apps" || c.APIResource != "deployments" || c.StoreID != w.StoreID || c.OperationID != w.OperationID || c.EffectID != w.EffectID || c.AttemptID != w.AttemptID || c.ResourceID != w.ResourceID || c.TargetDigest != w.TargetDigest || c.ExpectedUID != w.ExpectedUID || i.Challenge.TemplateDigest != w.TemplateDigest || !identifier.MatchString(c.RequestID) || len(c.Nonce) != 64 || c.ExecutorEpoch < 1 || c.IssuedAt.IsZero() || !c.ExpiresAt.After(c.IssuedAt) || c.ExpiresAt.Sub(c.IssuedAt) > time.Minute || i.DatabaseNow.Before(c.IssuedAt) || !i.DatabaseNow.Before(c.ExpiresAt) {
		return Authority{}, ErrProof
	}
	if t.Purpose != "observation_witness" || len(t.PublicKey) != 32 || !hash.MatchString(t.KeyDigest) || !hash.MatchString(t.BundleDigest) || t.KeyID != i.KeyID || t.KeyDigest != i.KeyDigest || t.BundleDigest != i.BundleDigest || i.KeyStatus != "active" || t.Epoch < 1 || t.Epoch != c.TrustEpoch || t.Epoch != i.CurrentTrustEpoch || t.NotBefore.IsZero() || i.DatabaseNow.Before(t.NotBefore) || !i.DatabaseNow.Before(t.NotAfter) {
		return Authority{}, ErrProof
	}
	a, err := s.authority.Current(ctx)
	if err != nil || a.Head != e.Head || a.Reference == "" || a.Reference != i.QualificationRef || a.Qualification.Binding() != e.Qualification || a.Qualification.SeparateKeys().Witness != t.KeyDigest || a.Qualification.Spec().Target.Namespace != c.Namespace || a.Qualification.Spec().Target.Deployment != c.Name || a.Qualification.Spec().Target.Container != c.Container || a.Qualification.Spec().Target.EndpointDigest != c.EndpointDigest || a.Qualification.Spec().Target.LeafSPKIDigest != c.LeafSPKIDigest || a.Qualification.CheckedAt().Before(i.DatabaseNow) || !a.Qualification.CheckedAt().Before(c.ExpiresAt) || !a.Qualification.CheckedAt().Before(t.NotAfter) {
		return Authority{}, ErrProof
	}
	if s.projection.Retained(e, a.Qualification.Spec()) != nil {
		return Authority{}, ErrProof
	}
	return a, nil
}

func clone(b Bundle) Bundle {
	return Bundle{slices.Clone(b.Namespace), slices.Clone(b.ServiceAccount), slices.Clone(b.DeploymentBefore), slices.Clone(b.ReplicaSets), slices.Clone(b.Pods), slices.Clone(b.ReplicaSet), slices.Clone(b.Pod), slices.Clone(b.DeploymentAfter)}
}
func same(a, b Bundle) bool {
	return slices.Equal(a.Namespace, b.Namespace) && slices.Equal(a.ServiceAccount, b.ServiceAccount) && slices.Equal(a.DeploymentBefore, b.DeploymentBefore) && slices.Equal(a.ReplicaSets, b.ReplicaSets) && slices.Equal(a.Pods, b.Pods) && slices.Equal(a.ReplicaSet, b.ReplicaSet) && slices.Equal(a.Pod, b.Pod) && slices.Equal(a.DeploymentAfter, b.DeploymentAfter)
}
