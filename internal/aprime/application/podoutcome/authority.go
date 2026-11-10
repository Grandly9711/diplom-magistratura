package podoutcome

import (
	"strings"
	"time"

	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	q "pipeline-tool/internal/aprime/application/platformqualification"
)

// ValidAuthority applies the separate v2 purpose/profile, exact external pins,
// floors and times after actual root signature verification. It grants no Sign.
func ValidAuthority(a freeze.Authority, anchor freeze.Anchor, spec q.Spec, domain string, now time.Time) bool {
	p, t := a.Policy, spec.Target
	return id.MatchString(anchor.AuthorityID) && id.MatchString(anchor.ScopeID) && p.Version == AuthorityVersion && p.PredicateType == PredicateType && p.AuthorityID == anchor.AuthorityID && p.ScopeID == anchor.ScopeID && p.ControlDomainID == anchor.ControlDomainID && p.ControlDomainID == domain &&
		p.Purpose == freeze.Purpose && p.Status == "active" && p.Algorithm == freeze.Algorithm && p.Epoch >= anchor.MinimumEpoch && anchor.MinimumEpoch > 0 && p.Revision >= anchor.MinimumRevision && anchor.MinimumRevision > 0 && id.MatchString(p.KeyID) &&
		p.KeyRef != "" && len(p.KeyRef) <= 4096 && strings.TrimSpace(p.KeyRef) == p.KeyRef && !strings.ContainsAny(p.KeyRef, "\x00\r\n\t") && len(p.PublicKeySPKI) > 0 && len(p.PublicKeySPKI) <= 1024 && hash.MatchString(p.PublicKeyDigest) &&
		a.BundleDigest == anchor.BundleDigest && hash.MatchString(a.BundleDigest) && a.RootKeyDigest == anchor.RootKeyDigest && hash.MatchString(a.RootKeyDigest) && len(anchor.RootPublicKey) == 32 &&
		p.Scope.Namespace == t.Namespace && p.Scope.Deployment == t.Deployment && p.Scope.Container == t.Container && p.Scope.EndpointDigest == t.EndpointDigest && p.Scope.LeafSPKIDigest == t.LeafSPKIDigest &&
		!now.IsZero() && !anchor.RootNotBefore.IsZero() && anchor.RootNotAfter.After(anchor.RootNotBefore) && !now.Before(anchor.RootNotBefore) && now.Before(anchor.RootNotAfter) &&
		!p.IssuedAt.IsZero() && !p.IssuedAt.Before(anchor.RootNotBefore) && !p.IssuedAt.After(now) && !p.NotBefore.IsZero() && !p.NotBefore.Before(anchor.RootNotBefore) && p.NotAfter.After(p.NotBefore) && !now.Before(p.NotBefore) && now.Before(p.NotAfter) && !p.NotAfter.After(anchor.RootNotAfter)
}
