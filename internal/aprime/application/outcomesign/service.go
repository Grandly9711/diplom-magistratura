// Package outcomesign issues a bounded KMS contact only after a new durable
// write-ahead marker and fresh exact frozen-payload verification. It accepts one
// cryptographically verified envelope per Attempt; it never mutates Kubernetes.
package outcomesign

import (
	"context"
	"errors"
	"regexp"
	"slices"
	"time"

	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
)

// ErrSigning returns no signed outcome on unavailable trust, exhausted budget,
// reused marker, malformed response, poison, signature or uncertain COMMIT.
var ErrSigning = errors.New("outcome signing rejected or unavailable")
var id = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)

// Expected retains a stable signing command ID and the independent CI/work input
// used for freeze. A new explicit retry uses a new ID and the SAME frozen bytes.
type Expected = freeze.Expected

// Snapshot joins current locked proof/authority, exact stored payload, optional
// accepted envelope and conservative signing contact accounting. Labels grant
// no crypto assurance; application verifies every saved or new envelope.
type Snapshot struct {
	Context                 freeze.Snapshot
	Frozen                  freeze.FrozenPayload
	Envelope                []byte
	RoundsUsed, RoundsLimit int64
}

// Start confirms either a newly committed two-contact marker, or an existing
// accepted envelope. Marker replay/lost acknowledgement never returns New=true.
type Start struct {
	New       bool
	CommandID string
	Envelope  []byte
}

// Result is one confirmed accepted envelope, or a freshly verified exact saved
// replay. StoredAt is DB metadata; only the actual envelope can be verified by an
// external consumer. reconciled_absent is never a successful deployment result.
type Result struct {
	CommandID, AttemptID, PayloadDigest, EnvelopeDigest string
	StoredAt                                            time.Time
	Replayed                                            bool
	Envelope                                            []byte
}

// HistoricalRead carries the stored receipt returned by aprime-pod-attestation-read.
// A consumer verifies its envelope against independently provisioned work and trust.
type HistoricalRead struct {
	Historical  bool
	Attestation Result
}

// Ledger commits a new marker and charges two possible contacts BEFORE network
// I/O. Complete holds current proof/authority locks, invokes run, then atomically
// records a canonical envelope/audit event. Refresh returns a new DB-time view
// in those same locks. Failed/lost COMMIT gives zero result, never an IO retry.
type Ledger interface {
	BeginOutcomeSigning(context.Context, Expected, string, func(context.Context, Snapshot) error) (Start, error)
	CompleteOutcomeSigning(context.Context, Expected, string, func(context.Context, Snapshot, func(context.Context) (Snapshot, error)) ([]byte, error)) (Result, error)
}

// Checks independently verifies current root/Witness/body/CI and exact frozen
// bytes. The implementation must not turn database valid/status rows into trust.
type Checks interface {
	VerifyFrozen(context.Context, freeze.Expected, freeze.Snapshot, freeze.FrozenPayload) (freeze.Candidate, error)
}

// Envelopes builds and verifies ECDSA P-256 ASN.1 DER signatures over exact DSSE
// PAE. Verify authenticates the same payload bytes it compares; keyid is no trust.
type Envelopes interface {
	BuildEnvelope(context.Context, freeze.Candidate, []byte) ([]byte, error)
	VerifyEnvelope(context.Context, freeze.Candidate, []byte) error
}

// Wire is public, exact digest/key material for the one configured provider.
// The digest is SHA-256(DSSE PAE), never SHA-256(payload) or a hex string to sign.
type Wire struct {
	KeyRef, KeyID, SigningInputDigest, PublicKeyDigest string
	PublicKeySPKI                                      []byte
}

// AuthorizedSigning transfers one two-contact sequence to the trusted KMS
// adapter. Copies share one claim. Recheck must run after each TLS handshake,
// before HTTP bytes; no redirect, fallback, automatic retry or third dial exists.
type AuthorizedSigning struct {
	wire    Wire
	once    chan struct{}
	recheck func(context.Context) error
}

// Claim consumes the one in-memory contact sequence. Zero, reused or copied
// commands refuse; it cannot create another grant from a database receipt.
func (c AuthorizedSigning) Claim() (Wire, func(context.Context) error, error) {
	if c.once == nil || c.recheck == nil {
		return Wire{}, nil, ErrSigning
	}
	select {
	case <-c.once:
		w := c.wire
		w.PublicKeySPKI = slices.Clone(w.PublicKeySPKI)
		return w, c.recheck, nil
	default:
		return Wire{}, nil, ErrSigning
	}
}

// KMS resolves one configured immutable key/version, compares its real SPKI, then
// signs one binary PAE digest. Credentials/endpoints come only from bootstrap.
type KMS interface {
	KeyRef() string
	Sign(context.Context, AuthorizedSigning) ([]byte, error)
}

// Service owns current proof and actual envelope checks. KMS access is separate
// from DB credentials; no opaque grant is emitted until marker COMMIT confirms.
type Service struct {
	ledger      Ledger
	checks      Checks
	envelopes   Envelopes
	kms         KMS
	authorityID string
}

// New wires explicit capabilities without I/O or ambient credential discovery.
func New(l Ledger, c Checks, e Envelopes, k KMS, authorityID string) (*Service, error) {
	if l == nil || c == nil || e == nil || k == nil || !id.MatchString(authorityID) || k.KeyRef() == "" {
		return nil, ErrSigning
	}
	return &Service{l, c, e, k, authorityID}, nil
}

func (s *Service) material(ctx context.Context, e Expected, snapshot Snapshot) (freeze.Candidate, error) {
	c, err := s.checks.VerifyFrozen(ctx, e, snapshot.Context, snapshot.Frozen)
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
func (s *Service) Sign(ctx context.Context, e Expected) (Result, error) {
	if s == nil || ctx.Err() != nil || !id.MatchString(e.CommandID) {
		return Result{}, ErrSigning
	}
	var initial freeze.Candidate
	start, err := s.ledger.BeginOutcomeSigning(ctx, e, s.authorityID, func(ctx context.Context, snapshot Snapshot) error {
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
	result, err := s.ledger.CompleteOutcomeSigning(ctx, e, s.authorityID, func(ctx context.Context, snapshot Snapshot, refresh func(context.Context) (Snapshot, error)) ([]byte, error) {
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
	if err != nil || ctx.Err() != nil || len(result.Envelope) == 0 || result.AttemptID != e.Outcome.Work.AttemptID || result.PayloadDigest != checked.PayloadDigest || s.envelopes.VerifyEnvelope(ctx, checked, result.Envelope) != nil {
		return Result{}, ErrSigning
	}
	result.Envelope = slices.Clone(result.Envelope)
	return result, nil
}
