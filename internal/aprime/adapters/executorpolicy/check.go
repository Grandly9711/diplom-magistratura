// Package executorpolicy implements PEP checks over independently supplied
// current authority. Neither key material nor an allow/valid flag is read from DB.
package executorpolicy

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"net/url"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/releasecrypto"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/application/releaseauth"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// ErrPolicy refuses missing, expired, foreign or revoked external authority.
var ErrPolicy = errors.New("executor: independent current policy rejected")

// ArtifactGrant is a frozen signed artifact permission with a separate current
// artifact-domain authority. Its custom predicate is explicitly pinned; this
// prototype permission does not assert OCI provenance or transparency inclusion.
type ArtifactGrant struct {
	Authority                                   releaseauth.Authority
	Envelope                                    []byte
	PayloadDigest, PredicateType, PolicyVersion string
}

// Policy is delivered by an authenticated/fresh external provider per check.
// Qualification refs must resolve to a platform-qualified supported profile;
// matching text alone is not an implementation of that provider or enrollment.
type Policy struct {
	Release                      releaseauth.Authority
	Artifact                     ArtifactGrant
	Session                      executor.Session
	ProfileRef, QualificationRef string
}

// Source supplies local pinned current policy without outbound lookup. Caller
// composition authenticates/freshens it; missing current revocation data refuses.
// A DB mirror or a cached Guard result cannot implement this trust boundary.
type Source interface {
	Current(context.Context, executor.Command) (Policy, error)
}

// Validator performs real DSSE checks plus exact body/session/profile checks.
// It is wired as a mandatory PEP capability and never issues a send token itself.
type Validator struct{ source Source }

var _ executor.Checks = (*Validator)(nil)

// New binds a non-nil external provider without I/O or ambient trust discovery.
func New(source Source) (*Validator, error) {
	if source == nil {
		return nil, ErrPolicy
	}
	return &Validator{source}, nil
}

// Check verifies release and artifact permissions again at every use boundary,
// including after TLS. All mutable evidence is consumed by non-mutating codecs.
func (v *Validator) Check(ctx context.Context, c executor.Command, s executor.Snapshot, clock executor.Clock) error {
	if v == nil || v.source == nil || clock == nil {
		return ErrPolicy
	}
	p, err := v.source.Current(ctx, c)
	if err != nil {
		return err
	}
	// This constructor remains v1-only. Matching qualification labels or a valid
	// v2 body never select the separate dual-root qualified entry point.
	if c.Context.Expected.CanonicalizationVersion != executor.TemplateBytesV1 {
		return ErrPolicy
	}
	return checkPolicy(ctx, c, s, clock, p)
}

// checkPolicy shares the unchanged release/artifact/ledger checks. Only the
// separate qualified entry point may select v2 after checking its opaque proof.
func checkPolicy(ctx context.Context, c executor.Command, s executor.Snapshot, clock executor.Clock, p Policy) error {
	if p.Session != c.Session || p.ProfileRef == "" || p.ProfileRef != s.ProfileRef || p.QualificationRef == "" || p.QualificationRef != s.QualificationRef || p.Release.PublicKeyDigest == p.Artifact.Authority.PublicKeyDigest {
		return ErrPolicy
	}
	if c.Context.Expected.SpecDigest != digest(c.Context.Intent.Template) {
		return ErrPolicy
	}
	w := executor.Wire{Namespace: c.Context.Expected.Namespace, Name: c.Context.Expected.DeploymentName, Container: c.Context.Expected.Container, ArtifactDigest: c.Context.Expected.ArtifactDigest, OwnerRef: c.OwnerRef, OwnerAnnotation: c.OwnerAnnotation, Body: c.Context.Intent.Template, Session: c.Session}
	if executorcodec.ValidateCreateProfile(c.Context.Expected.CanonicalizationVersion, w) != nil {
		return ErrPolicy
	}
	release, err := releaseauth.New(releasecrypto.Verifier{}, clock)
	if err != nil {
		return err
	}
	verified, err := release.Verify(ctx, s.Release, c.Context.Expected, p.Release)
	if err != nil {
		return err
	}
	if verified.Claims().Principal != c.Context.Intent.Principal {
		return ErrPolicy
	}
	a := p.Artifact.Authority
	now, err := clock.Now(ctx)
	if err != nil {
		return err
	}
	u, err := url.Parse(p.Artifact.PredicateType)
	if err != nil || !u.IsAbs() || a.Purpose != "artifact" || a.Status != "active" || a.Principal == "" || a.KeyID == "" || a.ControlDomainID != c.Context.Expected.ControlDomainID || a.TrustEpoch <= 0 || a.NotBefore.IsZero() || !now.Before(a.NotAfter) || now.Before(a.NotBefore) || len(a.PublicKey) != 32 || digest(a.PublicKey) != a.PublicKeyDigest || p.Artifact.PolicyVersion == "" || len(p.Artifact.Envelope) > 131072 {
		return ErrPolicy
	}
	checked, err := (dsse.Backend{}).Verify(ctx, p.Artifact.Envelope, sig.Expected{PayloadType: releaseauth.PayloadType, Digest: p.Artifact.PayloadDigest, PublicKey: a.PublicKey})
	if err != nil {
		return err
	}
	expiry, err := executorcodec.ArtifactExpiry(checked.Payload, executorcodec.ArtifactExpected{PredicateType: p.Artifact.PredicateType, ArtifactDigest: c.Context.Expected.ArtifactDigest, ControlDomainID: c.Context.Expected.ControlDomainID, Issuer: a.Principal, KeyID: a.KeyID, PolicyVersion: p.Artifact.PolicyVersion, TrustEpoch: a.TrustEpoch})
	if err != nil {
		return err
	}
	now, err = clock.Now(ctx)
	if err != nil {
		return err
	}
	if now.IsZero() || !now.Before(expiry) || expiry.After(a.NotAfter) || !now.Before(a.NotAfter) || now.Before(a.NotBefore) {
		return ErrPolicy
	}
	return ctx.Err()
}
func digest(data []byte) string {
	hash := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(hash[:])
}
