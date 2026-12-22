// Package truststatepublish publishes only revoked/suspected state from an
// enrolled SecurityOperator event. Active enrollment, restoration and rotation
// are separate protocols; this service grants no deployment or CI capability.
package truststatepublish

import (
	"context"
	"errors"
	"regexp"
	"slices"
	"time"

	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

// ErrPublication returns no confirmed delivery for untrusted, stale, superseded,
// conflicting or uncertain input. Existing distributed bytes are not recalled.
var ErrPublication = errors.New("trust state publication rejected or unavailable")

var id = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var digest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Source is immutable database-captured provenance, never caller actor_ref.
// Its LOGIN/OID and source sequence must be recorded in the source transaction.
// This metadata is outside the v1 signed KeyState; it is not an offline signed
// proof of the source event. The root signature authenticates the state itself.
type Source struct {
	Kind, ID, Actor string
	Revision        int64
	ActorOID        int64
	RecordedAt      time.Time
}

// Snapshot is a locked, untrusted store projection. Only the current event is
// returned; saved bytes are recovery data, not authority or future permission.
type Snapshot struct {
	Baseline                        offline.KeyState
	RootKeyDigest, AuthorityID      string
	Revision, Epoch                 int64
	Status                          string
	Source                          Source
	IssuedAt, NotAfter, DatabaseNow time.Time
	Payload, Envelope               []byte
	PayloadDigest, EnvelopeDigest   string
}

// Store owns RC transactions and source-before-stream locks. Freeze commits
// before it returns bytes for signing; Accept commits before Deliver. Callbacks
// run under current locks; any callback/COMMIT error returns no confirmed result.
// Deliver holds those locks through the local installation callback.
type Store interface {
	FreezeTrustState(context.Context, string, func(context.Context, Snapshot) ([]byte, string, error)) (Snapshot, error)
	AcceptTrustState(context.Context, string, []byte, string, func(context.Context, Snapshot) error) (Snapshot, error)
	DeliverTrustState(context.Context, string, func(context.Context, Snapshot) error) (Snapshot, error)
}

// Codec encodes the versioned public key state and calculates digests for the exact bytes
// presented to storage and signing. The publisher's separately enrolled signer supplies
// the signature.
type Codec interface {
	EncodeState(offline.KeyState) ([]byte, error)
	Digest([]byte) string
}

// Signer holds only this domain's explicit operator root. It signs the already
// committed exact payload; there is no implicit retry, refresh or KMS discovery.
type Signer interface {
	SignState(context.Context, []byte) ([]byte, error)
}

// Publication is the public envelope, external pins and source provenance
// installed together. Pins must be adopted independently by an offline consumer;
// their presence in this file alone does not create a trusted root.
type Publication struct {
	State         offline.KeyState
	Anchor        offline.StateAnchor
	Envelope      []byte
	PayloadDigest string
	Source        Source
}

// Sink installs a public bundle monotonically in an operator-provisioned stream.
// Failure (including uncertain fsync/rename) gives no confirmed delivery.
type Sink interface {
	Install(context.Context, Publication) error
}

// Ports are consumer-owned capabilities. The signer and publisher store belong
// to a separate process from Controller, Witness and outcome KMS signing.
type Ports struct {
	Store     Store
	Codec     Codec
	Signer    Signer
	Sink      Sink
	States    offline.States
	Authority freeze.AuthorityVerifier
	Witness   offline.WitnessAuthorities
}

// Config is trusted external enrollment: exact signed active baseline and
// original delegation under this purpose's root. Their historical signature is
// checked at every use; new validity is fixed by the source event, never replay.
type Config struct {
	Anchor                       offline.StateAnchor
	BaselineEnvelope, Delegation []byte
	AuthorityID                  string
}

// Service owns one independently enrolled stream. Construction clones public
// buffers and performs no I/O; invalid/missing authority returns no service.
type Service struct {
	p     Ports
	c     Config
	pod   bool
	event *Event
}

// New requires one explicit purpose/root/stream and all concrete capabilities.
// Signer construction must independently check its private/public correspondence.
func New(p Ports, c Config) (*Service, error) {
	a := c.Anchor
	if p.Store == nil || p.Codec == nil || p.Signer == nil || p.Sink == nil || p.States == nil || p.Authority == nil || p.Witness == nil ||
		!id.MatchString(a.SnapshotID) || !id.MatchString(a.ScopeID) || a.ControlDomainID == "" ||
		(a.Purpose != freeze.Purpose && a.Purpose != "observation_witness") || (a.Purpose == freeze.Purpose) != id.MatchString(c.AuthorityID) ||
		(a.Purpose == "observation_witness" && c.AuthorityID != "") || !digest.MatchString(a.EnvelopeDigest) || !digest.MatchString(a.RootKeyDigest) ||
		len(a.RootPublicKey) != 32 || a.MinimumEpoch < 1 || a.MinimumRevision < 1 || a.RootNotBefore.IsZero() || !a.RootNotAfter.After(a.RootNotBefore) ||
		len(c.BaselineEnvelope) == 0 || len(c.BaselineEnvelope) > 16384 || len(c.Delegation) == 0 || len(c.Delegation) > 16384 {
		return nil, ErrPublication
	}
	c.Anchor.RootPublicKey = slices.Clone(c.Anchor.RootPublicKey)
	c.BaselineEnvelope = slices.Clone(c.BaselineEnvelope)
	c.Delegation = slices.Clone(c.Delegation)
	return &Service{p: p, c: c}, nil
}

// Publish freezes exact bytes with confirmed COMMIT, signs only if no accepted
// envelope exists, rechecks actual root crypto/current source at acceptance, then
// installs under freshly acquired source locks. Every failure returns zero.
// Equal replay reconfirms storage/file durability, without a new signature/TTL.
func (s *Service) Publish(ctx context.Context) (Publication, error) {
	if s == nil || ctx.Err() != nil {
		return Publication{}, ErrPublication
	}
	sid := s.c.Anchor.SnapshotID
	frozen, err := s.p.Store.FreezeTrustState(ctx, sid, func(ctx context.Context, v Snapshot) ([]byte, string, error) {
		_, payload, err := s.current(ctx, v)
		if err != nil {
			return nil, "", err
		}
		return payload, s.p.Codec.Digest(payload), nil
	})
	if err != nil {
		return Publication{}, ErrPublication
	}
	_, payload, err := s.current(ctx, frozen)
	if err != nil || !slices.Equal(payload, frozen.Payload) {
		return Publication{}, ErrPublication
	}
	envelope := slices.Clone(frozen.Envelope)
	if len(envelope) == 0 {
		envelope, err = s.p.Signer.SignState(ctx, slices.Clone(payload))
		if err != nil {
			return Publication{}, ErrPublication
		}
	}
	envDigest := s.p.Codec.Digest(envelope)
	_, err = s.p.Store.AcceptTrustState(ctx, sid, envelope, envDigest, func(ctx context.Context, v Snapshot) error {
		pub, err := s.publication(ctx, v, envelope)
		if err != nil || pub.Anchor.EnvelopeDigest != envDigest || !slices.Equal(v.Payload, frozen.Payload) || v.Revision != frozen.Revision {
			return ErrPublication
		}
		return nil
	})
	if err != nil {
		return Publication{}, ErrPublication
	}
	var delivered Publication
	_, err = s.p.Store.DeliverTrustState(ctx, sid, func(ctx context.Context, v Snapshot) error {
		pub, err := s.publication(ctx, v, v.Envelope)
		if err != nil {
			return err
		}
		if err = s.p.Sink.Install(ctx, pub); err != nil {
			return err
		}
		delivered = pub
		return nil
	})
	if err != nil || ctx.Err() != nil || len(delivered.Envelope) == 0 {
		return Publication{}, ErrPublication
	}
	return delivered, nil
}

func (s *Service) baseline(ctx context.Context) (offline.KeyState, error) {
	c, a := s.c, s.c.Anchor
	b, err := s.p.States.VerifyState(ctx, slices.Clone(c.BaselineEnvelope), a)
	if err != nil || b.Version != offline.StateVersion || b.SnapshotID != a.SnapshotID || b.ScopeID != a.ScopeID || b.ControlDomainID != a.ControlDomainID || b.Purpose != a.Purpose || b.Status != "active" ||
		!id.MatchString(b.KeyID) || !digest.MatchString(b.KeyDigest) || !digest.MatchString(b.BundleDigest) || b.Epoch < a.MinimumEpoch || b.Revision < a.MinimumRevision ||
		b.IssuedAt.Before(a.RootNotBefore) || b.IssuedAt.Before(b.NotBefore) || !b.NotAfter.After(b.IssuedAt) || b.NotBefore.Before(a.RootNotBefore) || b.NotAfter.After(a.RootNotAfter) {
		return offline.KeyState{}, ErrPublication
	}
	if a.Purpose == freeze.Purpose {
		anchor := freeze.Anchor{AuthorityID: c.AuthorityID, ScopeID: a.ScopeID, ControlDomainID: a.ControlDomainID, BundleDigest: b.BundleDigest, RootKeyDigest: a.RootKeyDigest, MinimumEpoch: b.Epoch, MinimumRevision: 1, RootNotBefore: a.RootNotBefore, RootNotAfter: a.RootNotAfter, RootPublicKey: slices.Clone(a.RootPublicKey)}
		auth, err := s.p.Authority.VerifyAuthority(ctx, slices.Clone(c.Delegation), anchor)
		if err != nil || !s.validAuthority(auth, anchor, b) || auth.Policy.Epoch != b.Epoch || auth.Policy.KeyID != b.KeyID || auth.Policy.PublicKeyDigest != b.KeyDigest {
			return offline.KeyState{}, ErrPublication
		}
	} else {
		w, err := s.p.Witness.VerifyTrust(ctx, slices.Clone(c.Delegation), b.BundleDigest, slices.Clone(a.RootPublicKey))
		if err != nil || w.KeyID != b.KeyID || w.KeyDigest != b.KeyDigest || w.Epoch != b.Epoch || w.BundleDigest != b.BundleDigest || b.IssuedAt.Before(w.NotBefore) || !b.IssuedAt.Before(w.NotAfter) || w.NotBefore.Before(a.RootNotBefore) || w.NotAfter.After(a.RootNotAfter) {
			return offline.KeyState{}, ErrPublication
		}
	}
	return b, nil
}

func (s *Service) current(ctx context.Context, v Snapshot) (offline.KeyState, []byte, error) {
	if s.event != nil && !s.event.Equal(Event{
		SnapshotID: v.Baseline.SnapshotID, Revision: v.Revision, Epoch: v.Epoch,
		Status: v.Status, Source: v.Source, IssuedAt: v.IssuedAt, NotAfter: v.NotAfter,
	}) {
		return offline.KeyState{}, nil, ErrPublication
	}
	b, err := s.baseline(ctx)
	a := s.c.Anchor
	if err != nil || !sameState(b, v.Baseline) || v.RootKeyDigest != a.RootKeyDigest || v.AuthorityID != s.c.AuthorityID || v.Revision <= b.Revision || v.Epoch < b.Epoch ||
		(v.Status != "revoked" && v.Status != "suspected") || (b.Purpose == freeze.Purpose && (v.Status != "revoked" || v.Source.Kind != s.outcomeSource() || v.Source.ID != s.c.AuthorityID)) ||
		(b.Purpose == "observation_witness" && (v.Source.Kind != "witness_key" || v.Source.ID != b.KeyID)) ||
		v.Source.Revision < 1 || v.Source.Actor == "" || v.Source.ActorOID < 1 || v.Source.RecordedAt.IsZero() || v.Source.RecordedAt.After(v.IssuedAt) ||
		v.IssuedAt.IsZero() || v.DatabaseNow.Before(v.IssuedAt) || !v.DatabaseNow.Before(v.NotAfter) || v.IssuedAt.Before(a.RootNotBefore) || v.NotAfter.After(a.RootNotAfter) ||
		!v.NotAfter.Equal(v.IssuedAt.Add(30*time.Second)) || ctx.Err() != nil {
		return offline.KeyState{}, nil, ErrPublication
	}
	b.Revision, b.Epoch, b.Status = v.Revision, v.Epoch, v.Status
	b.IssuedAt, b.NotBefore, b.NotAfter = v.IssuedAt.UTC(), v.IssuedAt.UTC(), v.NotAfter.UTC()
	payload, err := s.p.Codec.EncodeState(b)
	if err != nil || len(payload) == 0 || len(payload) > 8192 || (len(v.Payload) != 0 && (!slices.Equal(payload, v.Payload) || v.PayloadDigest != s.p.Codec.Digest(payload))) {
		return offline.KeyState{}, nil, ErrPublication
	}
	return b, payload, nil
}

func (s *Service) publication(ctx context.Context, v Snapshot, envelope []byte) (Publication, error) {
	state, payload, err := s.current(ctx, v)
	if err != nil || len(v.Payload) == 0 || !slices.Equal(v.Payload, payload) || len(envelope) == 0 || len(envelope) > 16384 {
		return Publication{}, ErrPublication
	}
	a := s.c.Anchor
	a.EnvelopeDigest = s.p.Codec.Digest(envelope)
	a.MinimumEpoch, a.MinimumRevision = state.Epoch, state.Revision
	actual, err := s.p.States.VerifyState(ctx, slices.Clone(envelope), a)
	if err != nil || !sameState(actual, state) || (len(v.Envelope) > 0 && (!slices.Equal(v.Envelope, envelope) || v.EnvelopeDigest != a.EnvelopeDigest)) {
		return Publication{}, ErrPublication
	}
	a.RootPublicKey = nil // The file contains public pins, never self-selected trust.
	return Publication{State: state, Anchor: a, Envelope: slices.Clone(envelope), PayloadDigest: s.p.Codec.Digest(payload), Source: v.Source}, nil
}

func sameState(a, b offline.KeyState) bool {
	a.IssuedAt, b.IssuedAt = a.IssuedAt.UTC(), b.IssuedAt.UTC()
	a.NotBefore, b.NotBefore = a.NotBefore.UTC(), b.NotBefore.UTC()
	a.NotAfter, b.NotAfter = a.NotAfter.UTC(), b.NotAfter.UTC()
	return a == b
}
