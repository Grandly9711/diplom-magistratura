package outcomecurrent

import (
	"context"
	"slices"

	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

// PodHeadReader resolves a freshly confirmed active external policy head. It
// cannot publish/enroll or select a fallback. Verify requires exact retained pins
// before/after crypto and again after durable checkpoint/floor I/O.
type PodHeadReader interface {
	CurrentPodHead(context.Context) (pod.Head, error)
}

// PodPorts combines the unchanged checkpoint/floor protocol with the explicitly
// typed v2 verifier. Head may be absent only for deny adoption/historical recovery;
// Verify refuses without it. No operation-store, KMS or Kubernetes port is present.
type PodPorts struct {
	Store  Store
	Clock  Clock
	Codec  Codec
	Verify verify.Ports
	Head   PodHeadReader
}

// PodConfig fixes public v2 trust/qualification and an independently retained
// enrollment floor. Trust.Trust.AsOf must be zero; live verification supplies it.
type PodConfig struct {
	Floor Floor
	Trust verify.Config
}

// PodResult reports the exact successful v2 request and persisted checkpoint.
// It is bounded point-in-time knowledge, never ownership, mutation or a claim
// that independently read primary/head authorities are a distributed snapshot.
type PodResult struct {
	Outcome    verify.Result
	Checkpoint Receipt
}

// PodService reuses only checkpoint state/adopt/recovery primitives with v1.
// The v1 absence verifier/exit policy is never called or weakened for v2 success.
type PodService struct {
	state *Service
	p     PodPorts
	c     PodConfig
}

// NewPod validates and detaches explicit capabilities without I/O/time reads.
// Actual roots/state and the v2 payload are authenticated at every future use.
func NewPod(p PodPorts, c PodConfig) (*PodService, error) {
	if p.Store == nil || p.Clock == nil || p.Codec == nil || !uuid.MatchString(c.Floor.CheckpointID) || !uuid.MatchString(c.Floor.EnrollmentID) || c.Floor.Sequence < 1 || !hash.MatchString(c.Floor.Digest) || !c.Trust.Trust.AsOf.IsZero() || c.Trust.Trust.MaxSnapshotAgeMilliseconds < 1 || c.Trust.Trust.MaxSnapshotAgeMilliseconds > 30000 {
		return nil, ErrCurrent
	}
	for _, a := range []offline.StateAnchor{c.Trust.Trust.OutcomeState, c.Trust.Trust.WitnessState} {
		if !uuid.MatchString(a.SnapshotID) || !uuid.MatchString(a.ScopeID) || a.ControlDomainID == "" || !hash.MatchString(a.EnvelopeDigest) || !hash.MatchString(a.RootKeyDigest) || len(a.RootPublicKey) != 32 || a.MinimumEpoch < 1 || a.MinimumRevision < 1 || a.RootNotBefore.IsZero() || !a.RootNotAfter.After(a.RootNotBefore) {
			return nil, ErrCurrent
		}
	}
	check := c.Trust
	check.Trust.AsOf = check.Trust.OutcomeState.RootNotBefore
	if _, err := verify.New(p.Verify, check); err != nil {
		return nil, ErrCurrent
	}
	c.Trust = verify.CopyConfig(c.Trust)
	// These private methods consume only States, Store, Clock and Codec. They do
	// not parse authority/Statement profiles or call the legacy v1 Verify method.
	state := &Service{p: Ports{Store: p.Store, Clock: p.Clock, Codec: p.Codec, Verify: offline.Ports{States: p.Verify.States}}, c: Config{Floor: c.Floor, Trust: c.Trust.Trust}}
	return &PodService{state, p, c}, nil
}

// Adopt persists a root-signed deny independently of outcome/head availability.
// Known deny cannot be cleared by an old caller config or expired signed window.
func (s *PodService) Adopt(ctx context.Context, purpose string, bundle []byte) (Receipt, error) {
	if s == nil {
		return Receipt{}, ErrCurrent
	}
	return s.state.Adopt(ctx, purpose, bundle)
}

// InspectCheckpoint authenticates historical enrollment/state for explicit
// floor recovery; it grants neither current trust nor CI success.
func (s *PodService) InspectCheckpoint(ctx context.Context, h Head) (Receipt, error) {
	if s == nil {
		return Receipt{}, ErrCurrent
	}
	return s.state.InspectCheckpoint(ctx, h)
}

func (s *PodService) head(ctx context.Context, e verify.Expected) bool {
	if s.p.Head == nil || ctx.Err() != nil {
		return false
	}
	h, err := s.p.Head.CurrentPodHead(ctx)
	return err == nil && h == e.Pod.Head
}

// Verify uses wall-clock samples under the checkpoint lock, current signed
// status pair and fresh independent active head, then persists the exact next
// floor before output. Any expired/backward clock, rollback or unconfirmed
// persistence returns zero, even when a remote floor may already have advanced.
func (s *PodService) Verify(ctx context.Context, e verify.Expected, envelope []byte) (PodResult, error) {
	if s == nil || s.p.Head == nil || ctx.Err() != nil {
		return PodResult{}, ErrCurrent
	}
	e.Context = intake.CopyContext(e.Context)
	e.Pod.Work.Template = slices.Clone(e.Pod.Work.Template)
	envelope = slices.Clone(envelope)
	var result verify.Result
	var desired string
	saved, err := s.p.Store.Update(ctx, func(ctx context.Context, h Head) (Head, error) {
		now := s.p.Clock.Now().UTC()
		os, ws, err := s.state.load(ctx, h, now)
		if err != nil || os.Status != "active" || ws.Status != "active" || !s.head(ctx, e) {
			return Head{}, ErrCurrent
		}
		c := verify.CopyConfig(s.c.Trust)
		c.Trust.AsOf = now
		c.Trust.OutcomeStateEnvelope = slices.Clone(h.OutcomeEnvelope)
		c.Trust.WitnessStateEnvelope = slices.Clone(h.WitnessEnvelope)
		c.Trust.OutcomeState.EnvelopeDigest = s.p.Codec.Digest(h.OutcomeEnvelope)
		c.Trust.WitnessState.EnvelopeDigest = s.p.Codec.Digest(h.WitnessEnvelope)
		c.Trust.OutcomeState.MinimumEpoch, c.Trust.OutcomeState.MinimumRevision = os.Epoch, os.Revision
		c.Trust.WitnessState.MinimumEpoch, c.Trust.WitnessState.MinimumRevision = ws.Epoch, ws.Revision
		v, err := verify.New(s.p.Verify, c)
		if err != nil {
			return Head{}, ErrCurrent
		}
		result, err = v.Verify(ctx, e, envelope)
		if err != nil || !result.CISuccess || result.CurrentTrust || !s.head(ctx, e) {
			return Head{}, ErrCurrent
		}
		end := s.p.Clock.Now().UTC()
		if end.Before(now) || !end.Before(result.ValidUntil) {
			return Head{}, ErrCurrent
		}
		next, err := s.state.advance(h, end)
		if err != nil {
			return Head{}, err
		}
		desired, err = s.p.Codec.HeadDigest(next)
		return next, err
	})
	if err != nil || ctx.Err() != nil || !s.state.confirmed(saved, desired) {
		return PodResult{}, ErrCurrent
	}
	now := s.p.Clock.Now().UTC()
	if now.Before(saved.CheckedAt) || !now.Before(result.ValidUntil) || !s.head(ctx, e) {
		return PodResult{}, ErrCurrent
	}
	receipt, err := s.state.receipt(ctx, saved, now)
	if err != nil {
		return PodResult{}, ErrCurrent
	}
	end := s.p.Clock.Now().UTC()
	if end.Before(now) || !end.Before(result.ValidUntil) || ctx.Err() != nil {
		return PodResult{}, ErrCurrent
	}
	result.CurrentTrust = true
	return PodResult{result, receipt}, nil
}
