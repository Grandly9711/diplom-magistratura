// Package platformqualification authenticates an independently issued platform
// assertion against exact caller-retained enrollment and document pins. It does
// not inspect Kubernetes, enroll a platform or grant Executor dispatch authority.
package platformqualification

import (
	"context"
	"errors"
	"regexp"
	"slices"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/application/executor"
)

const (
	// Version and PayloadType define a new closed qualification protocol. They
	// do not extend any release, executor-policy or outcome v1 signed document.
	Version = "aprime-platform-qualification/v1"
	// PayloadType identifies the signed platform qualification document in its DSSE
	// envelope. The verifier supplies this type together with its independent payload
	// digest and root key.
	PayloadType = "application/vnd.aprime.platform-qualification.v1+json"
	// MaxEnvelopeBytes bounds untrusted encoded input before the crypto port.
	MaxEnvelopeBytes = 131072
)

var (
	// ErrConfiguration rejects absent mandatory verification/clock capabilities.
	ErrConfiguration = errors.New("platform qualification: invalid configuration")
	// ErrExpected refuses incomplete independent enrollment/reference pins.
	ErrExpected = errors.New("platform qualification: independent expected context rejected")
	// ErrTrust refuses wrong-purpose, reused, foreign or revoked root authority.
	ErrTrust = errors.New("platform qualification: authority rejected")
	// ErrSignature returns no result for invalid crypto, encoding or exact pins.
	ErrSignature = errors.New("platform qualification: signature or pinned bytes rejected")
	// ErrClaims refuses correctly signed assertions for a different enrollment.
	ErrClaims = errors.New("platform qualification: signed claims differ from enrollment")
	// ErrTime refuses stale/future/overlong leases or an observed backwards clock.
	ErrTime = errors.New("platform qualification: validity window rejected")
	hash    = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
	name    = regexp.MustCompile(`^[a-z0-9]([-a-z0-9]*[a-z0-9])?$`)
	uuid    = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
	image   = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9._:/-]*@sha256:[0-9a-f]{64}$`)
)

// Binding is the immutable reference a future versioned Plan/Guard/capsule must
// retain outside the qualification itself. Exact revision AND payload hash stop
// older or forked documents; the caller must independently keep these pins current.
type Binding struct {
	QualificationID string `json:"qualificationID"`
	Revision        int64  `json:"revision"`
	PayloadDigest   string `json:"payloadDigest"`
}

// Target pins the enrolled physical endpoint, namespace/SA incarnations and exact
// workload/image. Names alone do not survive namespace or ServiceAccount recreation.
type Target struct {
	ClusterIdentity   string `json:"clusterIdentity"`
	EndpointDigest    string `json:"endpointDigest"`
	CADigest          string `json:"caDigest"`
	LeafSPKIDigest    string `json:"leafSPKIDigest"`
	Namespace         string `json:"namespace"`
	NamespaceUID      string `json:"namespaceUID"`
	Deployment        string `json:"deployment"`
	Container         string `json:"container"`
	OwnerAnnotation   string `json:"ownerAnnotation"`
	OwnerRef          string `json:"ownerRef"`
	ServiceAccount    string `json:"serviceAccount"`
	ServiceAccountUID string `json:"serviceAccountUID"`
	Image             string `json:"image"`
	ArtifactDigest    string `json:"artifactDigest"`
}

// Platform commits the issuer's exact tested tuple and effective policy/evidence
// projections, including both Deployment and post-admission Pod restrictions.
// These signed assertions are not a live read or proof the platform stayed fixed.
type Platform struct {
	KubernetesVersion          string `json:"kubernetesVersion"`
	RuntimeName                string `json:"runtimeName"`
	RuntimeVersion             string `json:"runtimeVersion"`
	CNIName                    string `json:"cniName"`
	CNIVersion                 string `json:"cniVersion"`
	PSALevel                   string `json:"psaLevel"`
	PSAVersion                 string `json:"psaVersion"`
	DeploymentAdmissionDigest  string `json:"deploymentAdmissionDigest"`
	PodAdmissionDigest         string `json:"podAdmissionDigest"`
	NetworkPolicyDigest        string `json:"networkPolicyDigest"`
	QuotaDigest                string `json:"quotaDigest"`
	ServiceAccountPolicyDigest string `json:"serviceAccountPolicyDigest"`
	RuntimePolicyDigest        string `json:"runtimePolicyDigest"`
	EvidenceDigest             string `json:"evidenceDigest"`
}

// Spec is the comparable closed enrollment. Every field must match independent
// caller policy; the signed input cannot supply its own expected platform facts.
type Spec struct {
	Profile       string   `json:"profile"`
	SchemaDigest  string   `json:"schemaDigest"`
	PolicyVersion string   `json:"policyVersion"`
	Target        Target   `json:"target"`
	Platform      Platform `json:"platform"`
}

// Document is the issuer's short-lived assertion, never a dispatch capability.
// Active=false denies this exact reference; no active flag overrides other checks.
type Document struct {
	Version         string    `json:"version"`
	QualificationID string    `json:"qualificationID"`
	ControlDomainID string    `json:"controlDomainID"`
	AuthorityKeyID  string    `json:"authorityKeyID"`
	Principal       string    `json:"principal"`
	TrustEpoch      int64     `json:"trustEpoch"`
	Revision        int64     `json:"revision"`
	IssuedAt        time.Time `json:"issuedAt"`
	ExpiresAt       time.Time `json:"expiresAt"`
	Active          bool      `json:"active"`
	Spec            Spec      `json:"spec"`
}

// SeparateKeys names current externally registered roots in the other five trust
// domains. All must be present and distinct, including from the qualification root.
type SeparateKeys struct {
	Release, Artifact, ExecutorPolicy, Witness, Outcome string
}

// Expected is retained by the operator/current policy provider, separately from
// signed input. Replaying or restoring this whole trusted bootstrap is outside
// this verifier; a future runtime provider must authenticate/fence its current head.
type Expected struct {
	ControlDomainID string
	Binding         Binding
	Spec            Spec
	SeparateKeys    SeparateKeys
}

// Anchor is current purpose-scoped operator trust outside request/OperationStore.
// Rotation/revocation and epoch freshness are provider obligations at every use.
type Anchor struct {
	ControlDomainID, KeyID, Principal, Purpose, Status string
	TrustEpoch                                         int64
	PublicKeyDigest                                    string
	PublicKey                                          []byte `json:"-"`
	NotBefore, NotAfter                                time.Time
}

// Decoded is returned by the real crypto/closed-codec port for the SAME bytes.
// Hash/key correspondence belongs to that adapter, not a SQL metadata assertion.
type Decoded struct {
	Document                                       Document
	PayloadDigest, EnvelopeDigest, PublicKeyDigest string
}

// Verifier authenticates the exact fixed payload type/hash under the pinned key,
// ignores envelope keyid for trust selection and returns zero on malformed input.
type Verifier interface {
	Verify(context.Context, []byte, Binding, Anchor) (Decoded, error)
}

// Clock supplies trusted checking time; Executor integration must use its primary
// clock. The standalone operator diagnostic uses an explicit composition clock.
type Clock interface {
	Now(context.Context) (time.Time, error)
}

// Verified is an opaque observation of one check, not a cached send permit.
// Only Service creates nonzero values; callers must recheck at each future use.
type Verified struct {
	binding                 Binding
	spec                    Spec
	checkedAt, validUntil   time.Time
	domain, authorityDigest string
	separateKeys            SeparateKeys
	envelope                []byte
}

// Valid reports a completed local verification, never current dispatch authority.
func (v Verified) Valid() bool { return !v.checkedAt.IsZero() }

// Binding returns detached exact pins suitable for a NEW versioned consumer.
func (v Verified) Binding() Binding { return v.binding }

// Spec returns the independently matched enrollment, not live platform state.
func (v Verified) Spec() Spec { return v.spec }

// CheckedAt is the final trusted clock sample after signature/semantic checks.
func (v Verified) CheckedAt() time.Time { return v.checkedAt }

// ValidUntil is exclusive and never exceeds the current anchor's validity.
func (v Verified) ValidUntil() time.Time { return v.validUntil }

// ControlDomainID returns the independently matched authority scope. A token
// checked for another domain cannot be reused by an Executor policy consumer.
func (v Verified) ControlDomainID() string { return v.domain }

// AuthorityDigest identifies the actual checked public key, not an envelope hint.
func (v Verified) AuthorityDigest() string { return v.authorityDigest }

// SeparateKeys returns detached registry pins checked for trust-domain separation.
func (v Verified) SeparateKeys() SeparateKeys { return v.separateKeys }

// Envelope returns detached exact authenticated public bytes for a versioned
// outcome consumer. Retaining them grants no future qualification or signing.
func (v Verified) Envelope() []byte { return slices.Clone(v.envelope) }

// Service evaluates platform qualification against independently supplied expectations.
// Its verifier authenticates the document and its clock fixes the assessment time. A
// successful call returns the binding and validity of this qualification for use by the
// calling service.
type Service struct {
	verifier Verifier
	clock    Clock
}

// New wires mandatory ports without discovery, enrollment or cached approvals.
func New(verifier Verifier, clock Clock) (*Service, error) {
	if verifier == nil || clock == nil {
		return nil, ErrConfiguration
	}
	return &Service{verifier, clock}, nil
}

// Verify rechecks exact signed bytes, enrollment, separate roots and time for
// every call. No implicit pin update, floor initialization, fetch or retry occurs.
func (s *Service) Verify(ctx context.Context, envelope []byte, e Expected, a Anchor) (Verified, error) {
	if s == nil || s.verifier == nil || s.clock == nil {
		return Verified{}, ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return Verified{}, err
	}
	if !validExpected(e) || len(envelope) == 0 || len(envelope) > MaxEnvelopeBytes {
		return Verified{}, ErrExpected
	}
	if !validAnchor(a, e) {
		return Verified{}, ErrTrust
	}
	envelope = slices.Clone(envelope)
	a.PublicKey = slices.Clone(a.PublicKey)
	start, err := s.clock.Now(ctx)
	if err != nil {
		return Verified{}, err
	}
	if !anchorTime(a, start) {
		return Verified{}, ErrTime
	}
	decoded, err := s.verifier.Verify(ctx, slices.Clone(envelope), e.Binding, a)
	if err != nil {
		return Verified{}, ErrSignature
	}
	if decoded.PayloadDigest != e.Binding.PayloadDigest || decoded.PublicKeyDigest != a.PublicKeyDigest || !hash.MatchString(decoded.EnvelopeDigest) {
		return Verified{}, ErrSignature
	}
	d := decoded.Document
	if d.Version != Version || d.QualificationID != e.Binding.QualificationID || d.Revision != e.Binding.Revision || d.ControlDomainID != e.ControlDomainID || d.AuthorityKeyID != a.KeyID || d.Principal != a.Principal || d.TrustEpoch != a.TrustEpoch || !d.Active {
		return Verified{}, ErrClaims
	}
	if d.Spec != e.Spec {
		return Verified{}, ErrClaims
	}
	now, err := s.clock.Now(ctx)
	if err != nil {
		return Verified{}, err
	}
	if !anchorTime(a, now) || now.Before(start) || d.IssuedAt.IsZero() || now.Before(d.IssuedAt) || !now.Before(d.ExpiresAt) || !d.ExpiresAt.After(d.IssuedAt) || d.ExpiresAt.Sub(d.IssuedAt) > 120*time.Second || d.IssuedAt.Before(a.NotBefore) || d.ExpiresAt.After(a.NotAfter) {
		return Verified{}, ErrTime
	}
	if err = ctx.Err(); err != nil {
		return Verified{}, err
	}
	return Verified{binding: e.Binding, spec: e.Spec, checkedAt: now.UTC(), validUntil: d.ExpiresAt.UTC(), domain: e.ControlDomainID, authorityDigest: a.PublicKeyDigest, separateKeys: e.SeparateKeys, envelope: envelope}, nil
}

func validExpected(e Expected) bool {
	b, s, t, p := e.Binding, e.Spec, e.Spec.Target, e.Spec.Platform
	if !ref(e.ControlDomainID) || !ref(b.QualificationID) || b.Revision < 1 || !hash.MatchString(b.PayloadDigest) || s.Profile != executor.TemplateBytesV2 || s.SchemaDigest != executor.TemplateBytesV2SchemaDigest || !ref(s.PolicyVersion) {
		return false
	}
	for _, n := range []string{t.Namespace, t.Deployment, t.Container} {
		if len(n) > 63 || !name.MatchString(n) {
			return false
		}
	}
	if !uuid.MatchString(t.NamespaceUID) || !uuid.MatchString(t.ServiceAccountUID) || t.ServiceAccount != "app-runtime" || !ref(t.OwnerAnnotation) || !ref(t.OwnerRef) || len(t.Image) > 2048 || !image.MatchString(t.Image) || strings.Contains(t.Image, "://") || !strings.HasSuffix(t.Image, "@"+t.ArtifactDigest) || p.PSALevel != "restricted" {
		return false
	}
	for _, d := range []string{t.ClusterIdentity, t.EndpointDigest, t.CADigest, t.LeafSPKIDigest, t.ArtifactDigest, p.DeploymentAdmissionDigest, p.PodAdmissionDigest, p.NetworkPolicyDigest, p.QuotaDigest, p.ServiceAccountPolicyDigest, p.RuntimePolicyDigest, p.EvidenceDigest} {
		if !hash.MatchString(d) {
			return false
		}
	}
	for _, v := range []string{p.KubernetesVersion, p.RuntimeName, p.RuntimeVersion, p.CNIName, p.CNIVersion, p.PSAVersion} {
		if !ref(v) {
			return false
		}
	}
	keys := e.SeparateKeys
	seen := map[string]bool{}
	for _, d := range []string{keys.Release, keys.Artifact, keys.ExecutorPolicy, keys.Witness, keys.Outcome} {
		if !hash.MatchString(d) || seen[d] {
			return false
		}
		seen[d] = true
	}
	return true
}
func validAnchor(a Anchor, e Expected) bool {
	if a.ControlDomainID != e.ControlDomainID || !ref(a.KeyID) || !ref(a.Principal) || a.Purpose != "platform_qualification" || a.Status != "active" || a.TrustEpoch < 1 || len(a.PublicKey) != 32 || !hash.MatchString(a.PublicKeyDigest) {
		return false
	}
	k := e.SeparateKeys
	for _, d := range []string{k.Release, k.Artifact, k.ExecutorPolicy, k.Witness, k.Outcome} {
		if d == a.PublicKeyDigest {
			return false
		}
	}
	return true
}
func anchorTime(a Anchor, now time.Time) bool {
	return !now.IsZero() && !a.NotBefore.IsZero() && a.NotAfter.After(a.NotBefore) && !now.Before(a.NotBefore) && now.Before(a.NotAfter)
}
func ref(s string) bool {
	return s != "" && len(s) <= 1024 && strings.TrimSpace(s) == s && !strings.ContainsAny(s, "\x00\r\n\t")
}
