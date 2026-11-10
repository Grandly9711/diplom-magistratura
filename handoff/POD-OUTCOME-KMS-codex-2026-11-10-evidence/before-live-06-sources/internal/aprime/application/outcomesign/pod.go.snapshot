// This explicit v2 service shares only contact/envelope primitives with v1.
// Its proof types and current verification are separate; no v1 profile fallback.
package outcomesign

import (
	"context"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	"pipeline-tool/internal/aprime/application/podoutcome"
	"slices"
)

// PodExpected retains the independent v2 CI/terminal pins and one stable signing
// command. Explicit retry uses a new command and the same immutable payload.
type PodExpected = podoutcome.ExpectedFreeze

// PodSnapshot joins current locked proof/authority, exact stored payload, optional
// accepted envelope and conservative signing contact accounting. Labels grant
// no crypto assurance; application verifies every saved or new envelope.
type PodSnapshot struct {
	Context                 podoutcome.Snapshot
	Frozen                  freeze.FrozenPayload
	Envelope                []byte
	RoundsUsed, RoundsLimit int64
}

// PodLedger commits a new marker and charges two possible contacts BEFORE network
// I/O. Complete holds current proof/authority locks, invokes run, then atomically
// records a canonical envelope/audit event. Refresh returns a new DB-time view
// in those same locks. Failed/lost COMMIT gives zero result, never an IO retry.
type PodLedger interface {
	BeginPodOutcomeSigning(context.Context, PodExpected, string, func(context.Context, PodSnapshot) error) (Start, error)
	CompletePodOutcomeSigning(context.Context, PodExpected, string, func(context.Context, PodSnapshot, func(context.Context) (PodSnapshot, error)) ([]byte, error)) (Result, error)
}

// PodChecks independently verifies current root/Witness/body/CI and exact frozen
// bytes. The implementation must not turn database valid/status rows into trust.
type PodChecks interface {
	VerifyFrozen(context.Context, podoutcome.Expected, podoutcome.Snapshot, freeze.FrozenPayload) (freeze.Candidate, error)
}

// PodService owns current proof and actual envelope checks. KMS access is separate
// from DB credentials; no opaque grant is emitted until marker COMMIT confirms.
type PodService struct {
	ledger      PodLedger
	checks      PodChecks
	envelopes   Envelopes
	kms         KMS
	authorityID string
}

// NewPod wires explicit capabilities without I/O or ambient credential discovery.
func NewPod(l PodLedger, c PodChecks, e Envelopes, k KMS, authorityID string) (*PodService, error) {
	if l == nil || c == nil || e == nil || k == nil || !id.MatchString(authorityID) || k.KeyRef() == "" {
		return nil, ErrSigning
	}
	return &PodService{l, c, e, k, authorityID}, nil
}

func (s *PodService) material(ctx context.Context, e PodExpected, snapshot PodSnapshot) (freeze.Candidate, error) {
	c, err := s.checks.VerifyFrozen(ctx, e.Outcome, snapshot.Context, snapshot.Frozen)
	if err != nil || c.Authority.Policy.KeyRef != s.kms.KeyRef() || ctx.Err() != nil {
		return freeze.Candidate{}, ErrSigning
	}
	if len(snapshot.Envelope) > 0 && s.envelopes.VerifyEnvelope(ctx, c, slices.Clone(snapshot.Envelope)) != nil {
		return freeze.Candidate{}, ErrSigning
	}
	return c, nil
}

// Sign re-verifies exact frozen bytes before the marker and inside the current
// locked transaction. A saved valid envelope uses no KMS contact. Every failure
// returns zero, preserving charges/uncertainty and the original frozen payload.
func (s *PodService) Sign(ctx context.Context, e PodExpected) (Result, error) {
	if s == nil || ctx.Err() != nil || !id.MatchString(e.CommandID) {
		return Result{}, ErrSigning
	}
	var initial freeze.Candidate
	start, err := s.ledger.BeginPodOutcomeSigning(ctx, e, s.authorityID, func(ctx context.Context, snapshot PodSnapshot) error {
		var er error
		initial, er = s.material(ctx, e, snapshot)
		return er
	})
	if err != nil {
		return Result{}, err
	}
	if !start.New {
		if len(start.Envelope) == 0 || s.envelopes.VerifyEnvelope(ctx, initial, start.Envelope) != nil {
			return Result{}, ErrSigning
		}
		// Complete's read/commit path returns canonical stored metadata and does
		// the same current proof/envelope check without a new marker or contact.
	} else if start.CommandID != e.CommandID {
		return Result{}, ErrSigning
	}
	var checked freeze.Candidate
	result, err := s.ledger.CompletePodOutcomeSigning(ctx, e, s.authorityID, func(ctx context.Context, snapshot PodSnapshot, refresh func(context.Context) (PodSnapshot, error)) ([]byte, error) {
		c, er := s.material(ctx, e, snapshot)
		if er != nil || !slices.Equal(c.Payload, initial.Payload) {
			return nil, ErrSigning
		}
		checked = c
		if len(snapshot.Envelope) > 0 {
			return slices.Clone(snapshot.Envelope), nil
		}
		if !start.New || refresh == nil {
			return nil, ErrSigning
		}
		recheck := func(ctx context.Context) error {
			fresh, er := refresh(ctx)
			if er != nil {
				return er
			}
			v, er := s.material(ctx, e, fresh)
			if er != nil || !slices.Equal(v.Payload, c.Payload) || len(fresh.Envelope) > 0 {
				return ErrSigning
			}
			return nil
		}
		once := make(chan struct{}, 1)
		once <- struct{}{}
		p := c.Authority.Policy
		command := AuthorizedSigning{Wire{p.KeyRef, p.KeyID, c.SigningInputDigest, p.PublicKeyDigest, slices.Clone(p.PublicKeySPKI)}, once, recheck}
		signature, er := s.kms.Sign(ctx, command)
		if er != nil {
			return nil, er
		}
		// Refuse proof/authority expiry during a slow remote operation as well.
		if er = recheck(ctx); er != nil {
			return nil, er
		}
		envelope, er := s.envelopes.BuildEnvelope(ctx, c, signature)
		if er != nil || s.envelopes.VerifyEnvelope(ctx, c, envelope) != nil {
			return nil, ErrSigning
		}
		return envelope, nil
	})
	if err != nil || ctx.Err() != nil || len(result.Envelope) == 0 || result.AttemptID != e.Outcome.Pod.Work.AttemptID || result.PayloadDigest != checked.PayloadDigest || s.envelopes.VerifyEnvelope(ctx, checked, result.Envelope) != nil {
		return Result{}, ErrSigning
	}
	result.Envelope = slices.Clone(result.Envelope)
	return result, nil
}
