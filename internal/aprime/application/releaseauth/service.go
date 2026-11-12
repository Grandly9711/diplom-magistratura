// Package releaseauth verifies a release statement against independently supplied
// intake context and authority policy. A result is evidence for a caller, never a
// Guard permit, database approval, or authorization to dispatch by itself.
package releaseauth

import (
	"context"
	"errors"
	"regexp"
	"slices"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/target"
)

const (
	// PayloadType is the DSSE content type for in-toto Statements.
	PayloadType = "application/vnd.in-toto+json"
	// StatementType fixes the interpreted in-toto schema; other versions refuse.
	StatementType = "https://in-toto.io/Statement/v1"
	// MaxPayloadBytes bounds the narrow release predicate, not arbitrary attestations.
	MaxPayloadBytes = 65536
	// MaxEnvelopeBytes bounds encoded input before invoking the crypto port.
	MaxEnvelopeBytes = 131072
)

var (
	// ErrConfiguration refuses a service whose required ports are absent.
	ErrConfiguration = errors.New("release authorization: invalid configuration")
	// ErrContext refuses malformed independent context or unbounded material.
	ErrContext = errors.New("release authorization: expected context rejected")
	// ErrTrust refuses a key outside the externally pinned authority policy.
	ErrTrust = errors.New("release authorization: authority policy rejected")
	// ErrSignature refuses unauthenticated, ambiguous or differently pinned bytes.
	ErrSignature = errors.New("release authorization: signature or encoding rejected")
	// ErrClaims refuses a signed release for another request, target or authority.
	ErrClaims = errors.New("release authorization: signed claims differ from expected context")
	// ErrExpired refuses a release/key window that is not valid at the check time.
	ErrExpired = errors.New("release authorization: validity window rejected")
	digest     = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
	revision   = regexp.MustCompile(`^([0-9a-f]{40}|[0-9a-f]{64})$`)
)

// Expected comes from authenticated intake and its configured policy, never from
// decoding the statement being checked. SpecDigest must already name the agreed
// immutable spec projection. Config revisions are signed claims: repositories
// are allowlisted here; an Argo annotation cannot supply their authority.
type Expected struct {
	// ControlDomainID comes from registered store/operator identity, not a CR.
	ControlDomainID string `json:"controlDomainID"`
	// CanonicalizationVersion pins the upstream spec projection; this service
	// compares its digest and does not implement or select a canonicalizer.
	CanonicalizationVersion   string   `json:"canonicalizationVersion"`
	PredicateType             string   `json:"predicateType"`
	ArtifactDigest            string   `json:"artifactDigest"`
	SpecDigest                string   `json:"specDigest"`
	ClusterIdentity           string   `json:"clusterIdentity"`
	Namespace                 string   `json:"namespace"`
	ResourceName              string   `json:"resourceName"`
	DeploymentName            string   `json:"deploymentName"`
	Container                 string   `json:"container"`
	ClientRequestID           string   `json:"clientRequestID"`
	SourceRevision            string   `json:"sourceRevision"`
	AuthorizationLocator      string   `json:"authorizationLocator"`
	TransportProfile          string   `json:"transportProfile"`
	ExpectedDeploymentUID     string   `json:"expectedDeploymentUID,omitempty"`
	AllowedConfigRepositories []string `json:"allowedConfigRepositories"`
	TrustEpoch                int64    `json:"trustEpoch"`
}

// Authority is a current externally pinned registry snapshot. KeyID maps to
// Principal here, not via envelope keyid or a CR principal. The caller establishes
// policy authenticity and reloads/rechecks it at every eventual use site.
type Authority struct {
	ControlDomainID string    `json:"controlDomainID"`
	KeyID           string    `json:"keyID"`
	Principal       string    `json:"principal"`
	Purpose         string    `json:"purpose"`
	Status          string    `json:"status"`
	TrustEpoch      int64     `json:"trustEpoch"`
	NotBefore       time.Time `json:"notBefore"`
	NotAfter        time.Time `json:"notAfter"`
	PublicKeyDigest string    `json:"publicKeyDigest"`
	PublicKey       []byte    `json:"-"`
}

// Material contains a frozen fetched byte pair and its separately retained
// payload digest. This service fetches nothing and does not reconstruct signed
// bytes. Callers must not mutate inputs concurrently with a check.
type Material struct {
	Envelope, Payload []byte
	PayloadDigest     string
}

// Claims is the interpreted release predicate plus its Statement subject/type.
// IntentRevision is the signed config commit, distinct from SourceRevision.
// Decommission is deliberately unsupported in this first deploy-only profile.
type Claims struct {
	PredicateType           string    `json:"-"`
	ArtifactDigest          string    `json:"-"`
	ControlDomainID         string    `json:"controlDomainID"`
	CanonicalizationVersion string    `json:"canonicalizationVersion"`
	Principal               string    `json:"principal"`
	ReleaseAuthorityKeyID   string    `json:"releaseAuthorityKeyID"`
	AuthorizationLocator    string    `json:"authorizationLocator"`
	SourceRevision          string    `json:"sourceRevision"`
	IntentRevision          string    `json:"intentRevision"`
	ConfigRepository        string    `json:"configRepository"`
	SpecDigest              string    `json:"specDigest"`
	ClusterIdentity         string    `json:"clusterIdentity"`
	Namespace               string    `json:"namespace"`
	ResourceName            string    `json:"resourceName"`
	DeploymentName          string    `json:"deploymentName"`
	Container               string    `json:"container"`
	ClientRequestID         string    `json:"clientRequestID"`
	TransportProfile        string    `json:"transportProfile"`
	NotAfter                time.Time `json:"notAfter"`
	Action                  string    `json:"action"`
	ExpectedDeploymentUID   string    `json:"expectedDeploymentUID,omitempty"`
}

// Decoded is returned only by the verifying port after authenticating the SAME
// payload bytes it interprets. Hash/key correspondence is an adapter obligation;
// a database valid label is not an implementation of this port.
type Decoded struct {
	Claims                                         Claims
	Payload                                        []byte
	PayloadDigest, EnvelopeDigest, PublicKeyDigest string
}

// Verifier checks exact DSSE/Ed25519 bytes and the bounded Statement profile.
// It must ignore unauthenticated keyid for key selection and return zero on error.
type Verifier interface {
	Verify(context.Context, Material, Authority) (Decoded, error)
}

// Clock supplies the caller's trusted verification time. Infrastructure owns its
// source; a future DB-backed authorizer must use its accepted time policy.
type Clock interface {
	Now(context.Context) (time.Time, error)
}

// Verified retains detached bytes/claims from one check at one policy/time.
// Only Service can create a nonzero value. Its zero value has no evidence;
// even a nonzero value must be rechecked before future admission/dispatch.
type Verified struct {
	decoded   Decoded
	envelope  []byte
	checkedAt time.Time
	epoch     int64
}

// Valid distinguishes a completed local check from the unusable zero result.
// It does not express current permission to mutate a cluster.
func (v Verified) Valid() bool { return !v.checkedAt.IsZero() }

// Claims returns a detached value; a zero result contains no accepted claims.
func (v Verified) Claims() Claims { return v.decoded.Claims }

// Material returns copies of authenticated bytes for a future durable adapter.
func (v Verified) Material() Material {
	return Material{slices.Clone(v.envelope), slices.Clone(v.decoded.Payload), v.decoded.PayloadDigest}
}

// CheckedAt returns the Clock value used by the final validity check.
func (v Verified) CheckedAt() time.Time { return v.checkedAt }

// TrustEpoch returns the checked registry epoch, not a signed historical epoch.
func (v Verified) TrustEpoch() int64 { return v.epoch }

// EnvelopeDigest names the exact input envelope, including its unauthenticated hints.
func (v Verified) EnvelopeDigest() string { return v.decoded.EnvelopeDigest }

// Service combines a real signature port, independent context and a clock. It
// owns no keys, network/database capability, mutation or cached approval path.
type Service struct {
	verifier Verifier
	clock    Clock
}

// New wires non-nil ports without I/O; typed nil ports remain a composition error.
func New(verifier Verifier, clock Clock) (*Service, error) {
	if verifier == nil || clock == nil {
		return nil, ErrConfiguration
	}
	return &Service{verifier, clock}, nil
}

// Verify refuses wrong purpose/epoch, mismatched claims, expiry and cancellation
// with a zero result. Every invocation verifies again; it never trusts a stored
// result flag. No automatic fetch, retry, admission or dispatch occurs.
func (s *Service) Verify(ctx context.Context, material Material, expected Expected, authority Authority) (Verified, error) {
	if s == nil || s.verifier == nil || s.clock == nil {
		return Verified{}, ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return Verified{}, err
	}
	if !expected.valid() || len(material.Payload) == 0 || len(material.Payload) > MaxPayloadBytes || len(material.Envelope) == 0 || len(material.Envelope) > MaxEnvelopeBytes || !digest.MatchString(material.PayloadDigest) {
		return Verified{}, ErrContext
	}
	expected.AllowedConfigRepositories = slices.Clone(expected.AllowedConfigRepositories)
	authority.PublicKey = slices.Clone(authority.PublicKey)
	material.Payload = slices.Clone(material.Payload)
	material.Envelope = slices.Clone(material.Envelope)
	now, err := s.clock.Now(ctx)
	if err != nil {
		return Verified{}, err
	}
	if err = authority.valid(expected.TrustEpoch, expected.ControlDomainID, now); err != nil {
		return Verified{}, err
	}
	decoded, err := s.verifier.Verify(ctx, material, authority)
	if err != nil {
		return Verified{}, ErrSignature
	}
	if err = ctx.Err(); err != nil {
		return Verified{}, err
	}
	if !slices.Equal(decoded.Payload, material.Payload) || decoded.PayloadDigest != material.PayloadDigest || decoded.PublicKeyDigest != authority.PublicKeyDigest || !digest.MatchString(decoded.EnvelopeDigest) {
		return Verified{}, ErrSignature
	}
	if err = bind(decoded.Claims, expected, authority); err != nil {
		return Verified{}, err
	}
	now, err = s.clock.Now(ctx)
	if err != nil {
		return Verified{}, err
	}
	if err = authority.valid(expected.TrustEpoch, expected.ControlDomainID, now); err != nil {
		return Verified{}, err
	}
	if decoded.Claims.NotAfter.IsZero() || !now.Before(decoded.Claims.NotAfter) || decoded.Claims.NotAfter.After(authority.NotAfter) {
		return Verified{}, ErrExpired
	}
	if err = ctx.Err(); err != nil {
		return Verified{}, err
	}
	decoded.Payload = slices.Clone(decoded.Payload)
	return Verified{decoded, slices.Clone(material.Envelope), now.UTC(), expected.TrustEpoch}, nil
}

func bind(c Claims, e Expected, a Authority) error {
	if c.ControlDomainID != e.ControlDomainID || c.CanonicalizationVersion != e.CanonicalizationVersion ||
		c.PredicateType != e.PredicateType || c.ArtifactDigest != e.ArtifactDigest ||
		c.Principal != a.Principal || c.ReleaseAuthorityKeyID != a.KeyID ||
		c.SpecDigest != e.SpecDigest || c.ClusterIdentity != e.ClusterIdentity ||
		c.Namespace != e.Namespace || c.ResourceName != e.ResourceName ||
		c.DeploymentName != e.DeploymentName || c.Container != e.Container ||
		c.ClientRequestID != e.ClientRequestID || c.SourceRevision != e.SourceRevision ||
		c.AuthorizationLocator != e.AuthorizationLocator || c.TransportProfile != e.TransportProfile ||
		c.ExpectedDeploymentUID != e.ExpectedDeploymentUID || c.Action != "deploy" ||
		!revision.MatchString(c.IntentRevision) || !slices.Contains(e.AllowedConfigRepositories, c.ConfigRepository) {
		return ErrClaims
	}
	return nil
}

func (a Authority) valid(epoch int64, domain string, now time.Time) error {
	if a.ControlDomainID != domain || !reference(a.KeyID, 1024) || !reference(a.Principal, 1024) || a.Purpose != "release_authority" || a.Status != "active" || a.TrustEpoch != epoch || len(a.PublicKey) != 32 || !digest.MatchString(a.PublicKeyDigest) {
		return ErrTrust
	}
	if now.IsZero() || a.NotBefore.IsZero() || !a.NotAfter.After(a.NotBefore) || now.Before(a.NotBefore) || !now.Before(a.NotAfter) {
		return ErrExpired
	}
	return nil
}
func (e Expected) valid() bool {
	_, err := target.New(target.Fields{ClusterIdentity: e.ClusterIdentity, Namespace: e.Namespace, APIVersion: "apps/v1", Kind: "Deployment", Name: e.DeploymentName, Container: e.Container})
	_, crErr := target.New(target.Fields{ClusterIdentity: e.ClusterIdentity, Namespace: e.Namespace, APIVersion: "apps/v1", Kind: "Deployment", Name: e.ResourceName, Container: e.Container})
	if err != nil || crErr != nil || !reference(e.ControlDomainID, 1024) || !reference(e.CanonicalizationVersion, 128) || !digest.MatchString(e.ClusterIdentity) || !digest.MatchString(e.ArtifactDigest) || !digest.MatchString(e.SpecDigest) || !reference(e.PredicateType, 1024) || !reference(e.ClientRequestID, 1024) || !reference(e.AuthorizationLocator, 4096) || !revision.MatchString(e.SourceRevision) || e.TrustEpoch <= 0 || len(e.AllowedConfigRepositories) == 0 || len(e.AllowedConfigRepositories) > 32 {
		return false
	}
	if e.ExpectedDeploymentUID != "" && !reference(e.ExpectedDeploymentUID, 1024) {
		return false
	}
	for _, repository := range e.AllowedConfigRepositories {
		if !reference(repository, 4096) {
			return false
		}
	}
	switch e.TransportProfile {
	case "direct_mtls", "tor_exit_tls", "tor_onion_mtls":
		return true
	case "i2p_destination_tls":
		return e.CanonicalizationVersion == "aprime/deployment-template-bytes/v2"
	}
	return false
}
func reference(s string, max int) bool {
	return s != "" && len(s) <= max && strings.TrimSpace(s) == s && !strings.ContainsAny(s, "\x00\r\n\t")
}
