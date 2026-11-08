// Package outcomefreeze binds a separately rooted outcome authority and freezes
// exact Statement/DSSE signing-input bytes before any future KMS call. Database
// receipts and historical lookups are not signing capabilities or CI success.
package outcomefreeze

import (
	"context"
	"errors"
	"regexp"
	"strings"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
)

const (
	// AuthorityVersion is the one-target, externally rooted policy profile.
	AuthorityVersion = "aprime-outcome-authority/v1"
	// AuthorityPayloadType prevents a Witness/release signature being used as an
	// outcome policy signature, even if an operator misconfigures key material.
	AuthorityPayloadType = "application/vnd.aprime.outcome-authority.v1+json"
	// Purpose is independent of Witness/artifact/release trust domains and epochs.
	Purpose = "outcome_attestation"
	// Algorithm pins future KMS/public-key correspondence. No signing algorithm
	// or credential is selected from database/envelope keyid hints.
	Algorithm = "ecdsa-p256-sha256-asn1-der"
	// PredicateType is the project-local v1 observed-absence attestation profile.
	// Its frozen bytes remain unsigned until a later qualified signing stage.
	PredicateType = "https://example.invalid/aprime/verified-outcome/v1"
	// PayloadType authenticates the in-toto container through DSSE PAE.
	PayloadType = "application/vnd.in-toto+json"
	// MaxPayloadBytes keeps this first signing profile within the DSSE adapter's
	// accepted bound. Larger preparation-only statements are refused here.
	MaxPayloadBytes = 1 << 20
)

// ErrFreeze returns neither confirmed storage nor signing/publication permission
// for ambiguous, foreign, revoked, expired or conflicting material.
var ErrFreeze = errors.New("outcome authority or payload freeze rejected or unavailable")
var id = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var digest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Policy is the exact root-signed authority document. Scope is one independently
// enrolled target. KeyRef must name a provider's immutable key/version; a future
// KMS adapter must resolve it and match this SPKI, never silently follow an alias.
type Policy struct {
	Version         string    `json:"version"`
	AuthorityID     string    `json:"authorityID"`
	ControlDomainID string    `json:"controlDomainID"`
	ScopeID         string    `json:"scopeID"`
	Scope           obs.Scope `json:"scope"`
	Purpose         string    `json:"purpose"`
	Status          string    `json:"status"`
	Epoch           int64     `json:"epoch"`
	Revision        int64     `json:"revision"`
	KeyID           string    `json:"keyID"`
	KeyRef          string    `json:"keyRef"`
	Algorithm       string    `json:"algorithm"`
	PublicKeySPKI   []byte    `json:"publicKeySPKI"`
	PublicKeyDigest string    `json:"publicKeyDigest"`
	PredicateType   string    `json:"predicateType"`
	IssuedAt        time.Time `json:"issuedAt"`
	NotBefore       time.Time `json:"notBefore"`
	NotAfter        time.Time `json:"notAfter"`
}

// Anchor is trusted operator configuration outside PostgreSQL. Exact bundle/root
// digests and monotonic floors refuse rollback across process restart; current
// distribution/restore protection beyond these pins is a separate protocol.
type Anchor struct {
	AuthorityID, ScopeID, ControlDomainID, BundleDigest, RootKeyDigest string
	MinimumEpoch, MinimumRevision                                      int64
	RootNotBefore, RootNotAfter                                        time.Time
	RootPublicKey                                                      []byte `json:"-"`
}

// Authority is verified public policy plus exact external envelope/root pins.
// It is point-in-time data, never a KMS capability or a database valid label.
type Authority struct {
	Policy        Policy
	BundleDigest  string
	RootKeyDigest string
}

// AuthorityVerifier checks actual root DSSE bytes and the exact P-256 SPKI.
// Returned Policy must be the same authenticated payload; ambiguity returns zero.
// Time, scope, purpose, floors and registry comparison remain application rules.
type AuthorityVerifier interface {
	VerifyAuthority(context.Context, []byte, Anchor) (Authority, error)
}

func (a Authority) valid(anchor Anchor, scope obs.Scope, domain string, now time.Time) bool {
	p := a.Policy
	return id.MatchString(anchor.AuthorityID) && id.MatchString(anchor.ScopeID) &&
		p.Version == AuthorityVersion && p.AuthorityID == anchor.AuthorityID && p.ScopeID == anchor.ScopeID &&
		p.ControlDomainID == anchor.ControlDomainID && p.ControlDomainID == domain && p.Scope == scope &&
		p.Purpose == Purpose && p.Status == "active" && p.Algorithm == Algorithm && p.PredicateType == PredicateType &&
		p.Epoch >= anchor.MinimumEpoch && anchor.MinimumEpoch > 0 && p.Revision >= anchor.MinimumRevision && anchor.MinimumRevision > 0 &&
		id.MatchString(p.KeyID) && reference(p.KeyRef) && len(p.PublicKeySPKI) > 0 && len(p.PublicKeySPKI) <= 1024 && digest.MatchString(p.PublicKeyDigest) &&
		a.BundleDigest == anchor.BundleDigest && digest.MatchString(a.BundleDigest) && a.RootKeyDigest == anchor.RootKeyDigest && digest.MatchString(a.RootKeyDigest) && len(anchor.RootPublicKey) == 32 &&
		!now.IsZero() && !anchor.RootNotBefore.IsZero() && anchor.RootNotAfter.After(anchor.RootNotBefore) && !now.Before(anchor.RootNotBefore) && now.Before(anchor.RootNotAfter) &&
		!p.IssuedAt.IsZero() && !p.IssuedAt.Before(anchor.RootNotBefore) && !p.IssuedAt.After(now) && !p.NotBefore.IsZero() && !p.NotBefore.Before(anchor.RootNotBefore) && p.NotAfter.After(p.NotBefore) && !now.Before(p.NotBefore) && now.Before(p.NotAfter) && !p.NotAfter.After(anchor.RootNotAfter)
}

// ValidAt applies the existing one-target policy/floor/validity rules at an
// explicit time. Offline consumers must authenticate the policy with the external
// root first; this structural predicate alone verifies no signature or permission.
func (a Authority) ValidAt(anchor Anchor, scope obs.Scope, domain string, at time.Time) bool {
	return a.valid(anchor, scope, domain, at)
}

func reference(v string) bool {
	return v != "" && len(v) <= 4096 && strings.TrimSpace(v) == v && !strings.ContainsAny(v, "\x00\r\n\t")
}
