package outcomeverify

import (
	"context"
	"regexp"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
)

const (
	// StateVersion is a one-key, one-scope point-in-time revocation/status view.
	StateVersion = "aprime-offline-trust-state/v1"
	// StatePayloadType separates signed key state from authority and observations.
	StatePayloadType = "application/vnd.aprime.offline-trust-state.v1+json"
)

var uuid = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var digest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// KeyState is a root-signed status snapshot for one trust domain and enrolled
// target/key/bundle. Epoch is domain-specific, Revision is the snapshot stream
// sequence; neither can be learned from an untrusted outcome. Only active passes.
type KeyState struct {
	Version         string    `json:"version"`
	SnapshotID      string    `json:"snapshotID"`
	ControlDomainID string    `json:"controlDomainID"`
	ScopeID         string    `json:"scopeID"`
	Scope           obs.Scope `json:"scope"`
	Purpose         string    `json:"purpose"`
	Epoch           int64     `json:"epoch"`
	Revision        int64     `json:"revision"`
	KeyID           string    `json:"keyID"`
	KeyDigest       string    `json:"keyDigest"`
	BundleDigest    string    `json:"bundleDigest"`
	Status          string    `json:"status"`
	IssuedAt        time.Time `json:"issuedAt"`
	NotBefore       time.Time `json:"notBefore"`
	NotAfter        time.Time `json:"notAfter"`
}

// StateAnchor pins one public state envelope/root and stream floors outside the
// candidate. It uses that domain's authority root. Distribution and monotonic
// storage of newer pins remain the caller's responsibility, without auto-fetch.
type StateAnchor struct {
	SnapshotID, ScopeID, ControlDomainID, Purpose string
	EnvelopeDigest, RootKeyDigest                 string
	MinimumEpoch, MinimumRevision                 int64
	RootNotBefore, RootNotAfter                   time.Time
	RootPublicKey                                 []byte `json:"-"`
}

// States verifies actual root DSSE before decoding one canonical KeyState.
// The application checks purpose/scope/key/status/epoch/time after crypto.
type States interface {
	VerifyState(context.Context, []byte, StateAnchor) (KeyState, error)
}

func (d KeyState) valid(a StateAnchor, scope obs.Scope, at time.Time, maxAge int64) bool {
	return d.Version == StateVersion && uuid.MatchString(a.SnapshotID) && uuid.MatchString(a.ScopeID) &&
		d.SnapshotID == a.SnapshotID && d.ControlDomainID == a.ControlDomainID && a.ControlDomainID != "" && d.ScopeID == a.ScopeID && d.Scope == scope &&
		d.Purpose == a.Purpose && d.Status == "active" && uuid.MatchString(d.KeyID) && digest.MatchString(d.KeyDigest) && digest.MatchString(d.BundleDigest) &&
		a.MinimumEpoch > 0 && a.MinimumRevision > 0 && d.Epoch >= a.MinimumEpoch && d.Revision >= a.MinimumRevision &&
		digest.MatchString(a.EnvelopeDigest) && digest.MatchString(a.RootKeyDigest) && len(a.RootPublicKey) == 32 &&
		!at.IsZero() && !a.RootNotBefore.IsZero() && a.RootNotAfter.After(a.RootNotBefore) && !at.Before(a.RootNotBefore) && at.Before(a.RootNotAfter) &&
		!d.IssuedAt.IsZero() && !d.IssuedAt.Before(a.RootNotBefore) && !d.IssuedAt.After(at) && maxAge > 0 && maxAge <= 86400000 && at.Sub(d.IssuedAt) < time.Duration(maxAge)*time.Millisecond &&
		!d.NotBefore.IsZero() && !d.NotBefore.Before(a.RootNotBefore) && !d.IssuedAt.Before(d.NotBefore) && d.NotAfter.After(d.NotBefore) && !d.NotAfter.After(a.RootNotAfter) && !at.Before(d.NotBefore) && at.Before(d.NotAfter)
}
