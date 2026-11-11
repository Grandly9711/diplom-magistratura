package outcomecurrent

import (
	"context"
	"math"
	"regexp"
	"slices"
	"time"

	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

var uuid = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Service owns one immutable enrollment and externally retained floor. It must
// be recreated with a newer external floor after independently retaining a
// receipt; no local file silently promotes itself into that external authority.
type Service struct {
	p Ports
	c Config
}

// InspectCheckpoint authenticates stored historical envelopes, enrollment,
// floor and clock high-water metadata without persistence or outcome validation.
// Recovery uses it before installation; its receipt grants no freshness/CI permit.
func (s *Service) InspectCheckpoint(ctx context.Context, h Head) (Receipt, error) {
	if s == nil || ctx.Err() != nil {
		return Receipt{}, ErrCurrent
	}
	return s.receipt(ctx, h, s.p.Clock.Now().UTC())
}

// New validates public wiring and clones buffers without I/O or clock reads.
// Baselines/root signatures and persistent head are checked at each method use.
func New(p Ports, c Config) (*Service, error) {
	if p.Store == nil || p.Clock == nil || p.Codec == nil || !uuid.MatchString(c.Floor.CheckpointID) || !uuid.MatchString(c.Floor.EnrollmentID) || c.Floor.Sequence < 1 || !hash.MatchString(c.Floor.Digest) || !c.Trust.AsOf.IsZero() || c.Trust.MaxSnapshotAgeMilliseconds < 1 || c.Trust.MaxSnapshotAgeMilliseconds > 30000 {
		return nil, ErrCurrent
	}
	for _, a := range []offline.StateAnchor{c.Trust.OutcomeState, c.Trust.WitnessState} {
		if !uuid.MatchString(a.SnapshotID) || !uuid.MatchString(a.ScopeID) || a.ControlDomainID == "" || !hash.MatchString(a.EnvelopeDigest) || !hash.MatchString(a.RootKeyDigest) || len(a.RootPublicKey) != 32 || a.MinimumEpoch < 1 || a.MinimumRevision < 1 || a.RootNotBefore.IsZero() || !a.RootNotAfter.After(a.RootNotBefore) {
			return nil, ErrCurrent
		}
	}
	// Existing constructor is pure. This nonzero enrollment time is used only
	// for wiring validation; every actual verification replaces it with Clock.
	check := c.Trust
	check.AsOf = check.OutcomeState.RootNotBefore
	if _, err := offline.New(p.Verify, check); err != nil {
		return nil, ErrCurrent
	}
	c.Trust.Authority.RootPublicKey = slices.Clone(c.Trust.Authority.RootPublicKey)
	c.Trust.OutcomeState.RootPublicKey = slices.Clone(c.Trust.OutcomeState.RootPublicKey)
	c.Trust.WitnessState.RootPublicKey = slices.Clone(c.Trust.WitnessState.RootPublicKey)
	c.Trust.AuthorityEnvelope = slices.Clone(c.Trust.AuthorityEnvelope)
	c.Trust.WitnessBundle = slices.Clone(c.Trust.WitnessBundle)
	c.Trust.OutcomeStateEnvelope = slices.Clone(c.Trust.OutcomeStateEnvelope)
	c.Trust.WitnessStateEnvelope = slices.Clone(c.Trust.WitnessStateEnvelope)
	return &Service{p, c}, nil
}

// Adopt accepts only a fresh signed deny for the explicitly selected purpose.
// It persists independently of outcome verification and of the companion state's
// freshness. Equal known deny replay may reconfirm durability after expiry, but
// cannot change signed times, restore active trust or weaken a revoked status.
func (s *Service) Adopt(ctx context.Context, purpose string, bundle []byte) (Receipt, error) {
	return s.adopt(ctx, purpose, bundle, nil)
}

func (s *Service) adopt(ctx context.Context, purpose string, bundle []byte, pin *DeliveryPin) (Receipt, error) {
	if s == nil || ctx.Err() != nil || (purpose != Outcome && purpose != Witness) {
		return Receipt{}, ErrCurrent
	}
	envelope, err := s.p.Codec.PublicationEnvelope(slices.Clone(bundle))
	if err != nil || len(envelope) == 0 || len(envelope) > 16384 {
		return Receipt{}, ErrCurrent
	}
	var pinnedDigest string
	if pin != nil {
		pinnedDigest = s.p.Codec.Digest(envelope)
		if pinnedDigest != pin.EnvelopeDigest {
			return Receipt{}, ErrCurrent
		}
	}
	var accepted offline.KeyState
	var replay bool
	var desiredDigest string
	saved, err := s.p.Store.Update(ctx, func(ctx context.Context, h Head) (Head, error) {
		now := s.p.Clock.Now().UTC()
		os, ws, err := s.load(ctx, h, now)
		if err != nil {
			return Head{}, err
		}
		old, base, anchor, err := s.enrollment(ctx, purpose, os, ws)
		if err != nil {
			return Head{}, err
		}
		accepted, err = s.state(ctx, envelope, anchor, base)
		if err != nil {
			return Head{}, err
		}
		if accepted.Status == "active" || accepted.Revision < old.Revision || accepted.Epoch < old.Epoch || rank(accepted.Status) < rank(old.Status) {
			return Head{}, ErrCurrent
		}
		previous := h.OutcomeEnvelope
		if purpose == Witness {
			previous = h.WitnessEnvelope
		}
		replay = accepted.Revision == old.Revision
		if pin != nil && (replay || !pin.matches(accepted, pinnedDigest)) {
			return Head{}, ErrCurrent
		}
		if replay && !slices.Equal(envelope, previous) {
			return Head{}, ErrCurrent
		}
		if !replay && !s.fresh(accepted, anchor, now) {
			return Head{}, ErrCurrent
		}
		if purpose == Outcome {
			h.OutcomeEnvelope = slices.Clone(envelope)
		} else {
			h.WitnessEnvelope = slices.Clone(envelope)
		}
		next, err := s.advance(h, now)
		if err != nil {
			return Head{}, err
		}
		desiredDigest, err = s.p.Codec.HeadDigest(next)
		return next, err
	})
	if err != nil || ctx.Err() != nil || !s.confirmed(saved, desiredDigest) {
		return Receipt{}, ErrCurrent
	}
	now := s.p.Clock.Now().UTC()
	anchor := s.c.Trust.OutcomeState
	if purpose == Witness {
		anchor = s.c.Trust.WitnessState
	}
	if now.Before(saved.CheckedAt) || (!replay && !s.fresh(accepted, anchor, now)) {
		return Receipt{}, ErrCurrent
	}
	r, err := s.receipt(ctx, saved, now)
	end := s.p.Clock.Now().UTC()
	if err != nil || end.Before(now) || (!replay && !s.fresh(accepted, anchor, end)) {
		return Receipt{}, ErrCurrent
	}
	return r, nil
}

// Verify authenticates the stored pair under one cross-process lock, uses wall
// time in the existing full outcome verifier, persists the clock/sequence before
// returning, and rechecks time after I/O. A known deny never falls back to the
// original active bytes, even after expiry or with an old caller configuration.
func (s *Service) Verify(ctx context.Context, e offline.Expected, envelope []byte) (Result, error) {
	if s == nil || ctx.Err() != nil {
		return Result{}, ErrCurrent
	}
	envelope = slices.Clone(envelope)
	var verified offline.Result
	var desiredDigest string
	saved, err := s.p.Store.Update(ctx, func(ctx context.Context, h Head) (Head, error) {
		now := s.p.Clock.Now().UTC()
		os, ws, err := s.load(ctx, h, now)
		if err != nil || os.Status != "active" || ws.Status != "active" {
			return Head{}, ErrCurrent
		}
		c := s.c.Trust
		c.AsOf = now
		c.OutcomeStateEnvelope = slices.Clone(h.OutcomeEnvelope)
		c.WitnessStateEnvelope = slices.Clone(h.WitnessEnvelope)
		c.OutcomeState.EnvelopeDigest = s.p.Codec.Digest(h.OutcomeEnvelope)
		c.WitnessState.EnvelopeDigest = s.p.Codec.Digest(h.WitnessEnvelope)
		c.OutcomeState.MinimumEpoch, c.OutcomeState.MinimumRevision = os.Epoch, os.Revision
		c.WitnessState.MinimumEpoch, c.WitnessState.MinimumRevision = ws.Epoch, ws.Revision
		v, err := offline.New(s.p.Verify, c)
		if err != nil {
			return Head{}, ErrCurrent
		}
		verified, err = v.Verify(ctx, e, envelope)
		if err != nil || verified.CISuccess {
			return Head{}, ErrCurrent
		}
		end := s.p.Clock.Now().UTC()
		if end.Before(now) || !end.Before(verified.ValidUntil) {
			return Head{}, ErrCurrent
		}
		next, err := s.advance(h, end)
		if err != nil {
			return Head{}, err
		}
		desiredDigest, err = s.p.Codec.HeadDigest(next)
		return next, err
	})
	if err != nil || ctx.Err() != nil || !s.confirmed(saved, desiredDigest) {
		return Result{}, ErrCurrent
	}
	now := s.p.Clock.Now().UTC()
	if now.Before(saved.CheckedAt) || !now.Before(verified.ValidUntil) {
		return Result{}, ErrCurrent
	}
	receipt, err := s.receipt(ctx, saved, now)
	if err != nil {
		return Result{}, err
	}
	end := s.p.Clock.Now().UTC()
	if end.Before(now) || !end.Before(verified.ValidUntil) {
		return Result{}, ErrCurrent
	}
	return Result{verified, receipt}, nil
}

func (s *Service) load(ctx context.Context, h Head, now time.Time) (offline.KeyState, offline.KeyState, error) {
	f := s.c.Floor
	d, err := s.p.Codec.HeadDigest(h)
	if err != nil || h.Version != Version || h.CheckpointID != f.CheckpointID || h.EnrollmentID != f.EnrollmentID || h.Sequence < f.Sequence || h.Sequence == math.MaxInt64 ||
		(h.Sequence == f.Sequence && d != f.Digest) || h.CheckedAt.IsZero() || now.IsZero() || now.Before(h.CheckedAt) || ctx.Err() != nil {
		return offline.KeyState{}, offline.KeyState{}, ErrCurrent
	}
	base, err := s.baseline(ctx, Outcome)
	if err != nil {
		return offline.KeyState{}, offline.KeyState{}, err
	}
	os, err := s.state(ctx, h.OutcomeEnvelope, s.c.Trust.OutcomeState, base)
	if err != nil || os.IssuedAt.After(h.CheckedAt) {
		return offline.KeyState{}, offline.KeyState{}, ErrCurrent
	}
	base, err = s.baseline(ctx, Witness)
	if err != nil {
		return offline.KeyState{}, offline.KeyState{}, err
	}
	ws, err := s.state(ctx, h.WitnessEnvelope, s.c.Trust.WitnessState, base)
	if err != nil || ws.IssuedAt.After(h.CheckedAt) {
		return offline.KeyState{}, offline.KeyState{}, ErrCurrent
	}
	return os, ws, nil
}

func (s *Service) baseline(ctx context.Context, purpose string) (offline.KeyState, error) {
	a, raw := s.c.Trust.OutcomeState, s.c.Trust.OutcomeStateEnvelope
	if purpose == Witness {
		a, raw = s.c.Trust.WitnessState, s.c.Trust.WitnessStateEnvelope
	}
	b, err := s.p.Verify.States.VerifyState(ctx, slices.Clone(raw), a)
	if err != nil || !s.identity(b, a) || b.Status != "active" || b.Revision < a.MinimumRevision || b.Epoch < a.MinimumEpoch {
		return offline.KeyState{}, ErrCurrent
	}
	return b, nil
}

func (s *Service) state(ctx context.Context, raw []byte, a offline.StateAnchor, base offline.KeyState) (offline.KeyState, error) {
	a.EnvelopeDigest = s.p.Codec.Digest(raw)
	v, err := s.p.Verify.States.VerifyState(ctx, slices.Clone(raw), a)
	if err != nil || !s.identity(v, a) || v.KeyID != base.KeyID || v.KeyDigest != base.KeyDigest || v.BundleDigest != base.BundleDigest || v.Revision < base.Revision || v.Epoch < base.Epoch ||
		(v.Status != "active" && v.Status != "suspected" && v.Status != "revoked") || v.Revision == base.Revision && a.EnvelopeDigest != s.baselineDigest(a.Purpose) ||
		v.Status == "active" && (v.Revision != base.Revision || a.EnvelopeDigest != s.baselineDigest(a.Purpose)) ||
		v.Status != "active" && (v.Revision <= base.Revision || !v.NotBefore.Equal(v.IssuedAt) || !v.NotAfter.Equal(v.IssuedAt.Add(30*time.Second)) || (a.Purpose == Outcome && v.Status != "revoked")) {
		return offline.KeyState{}, ErrCurrent
	}
	return v, nil
}

func (s *Service) identity(v offline.KeyState, a offline.StateAnchor) bool {
	return v.Version == offline.StateVersion && v.SnapshotID == a.SnapshotID && v.ScopeID == a.ScopeID && v.ControlDomainID == a.ControlDomainID && v.Scope == s.c.Trust.Scope && v.Purpose == a.Purpose &&
		uuid.MatchString(v.KeyID) && hash.MatchString(v.KeyDigest) && hash.MatchString(v.BundleDigest) && v.Epoch > 0 && v.Revision > 0 && !v.IssuedAt.IsZero() && !v.NotBefore.IsZero() &&
		!v.NotBefore.Before(a.RootNotBefore) && !v.IssuedAt.Before(v.NotBefore) && v.NotAfter.After(v.IssuedAt) && !v.NotAfter.After(a.RootNotAfter)
}
func (s *Service) fresh(v offline.KeyState, a offline.StateAnchor, now time.Time) bool {
	return !now.Before(a.RootNotBefore) && now.Before(a.RootNotAfter) && !now.Before(v.NotBefore) && !v.IssuedAt.After(now) && now.Before(v.NotAfter) && now.Sub(v.IssuedAt) < time.Duration(s.c.Trust.MaxSnapshotAgeMilliseconds)*time.Millisecond
}
func (s *Service) baselineDigest(purpose string) string {
	if purpose == Outcome {
		return s.c.Trust.OutcomeState.EnvelopeDigest
	}
	return s.c.Trust.WitnessState.EnvelopeDigest
}
func (s *Service) enrollment(ctx context.Context, purpose string, os, ws offline.KeyState) (offline.KeyState, offline.KeyState, offline.StateAnchor, error) {
	b, err := s.baseline(ctx, purpose)
	if purpose == Outcome {
		return os, b, s.c.Trust.OutcomeState, err
	}
	return ws, b, s.c.Trust.WitnessState, err
}
func (s *Service) advance(h Head, now time.Time) (Head, error) {
	if h.Sequence >= math.MaxInt64-1 || now.Before(h.CheckedAt) {
		return Head{}, ErrCurrent
	}
	h.Sequence++
	h.CheckedAt = now.UTC()
	return h, nil
}
func rank(status string) int {
	switch status {
	case "active":
		return 0
	case "suspected":
		return 1
	case "revoked":
		return 2
	}
	return -1
}
func (s *Service) receipt(ctx context.Context, h Head, now time.Time) (Receipt, error) {
	os, ws, err := s.load(ctx, h, now)
	if err != nil {
		return Receipt{}, err
	}
	d, err := s.p.Codec.HeadDigest(h)
	if err != nil {
		return Receipt{}, ErrCurrent
	}
	cursor := func(v offline.KeyState, raw []byte) Cursor {
		return Cursor{v.SnapshotID, s.p.Codec.Digest(raw), v.Status, v.Epoch, v.Revision}
	}
	return Receipt{Floor: Floor{h.CheckpointID, h.EnrollmentID, h.Sequence, d}, CheckedAt: h.CheckedAt, Outcome: cursor(os, h.OutcomeEnvelope), Witness: cursor(ws, h.WitnessEnvelope)}, nil
}

// A confirmed reply must be the exact prepared next head, not a valid older
// signed pair. Persistence itself remains the store capability's responsibility.
func (s *Service) confirmed(h Head, want string) bool {
	actual, err := s.p.Codec.HeadDigest(h)
	return err == nil && hash.MatchString(want) && actual == want
}
