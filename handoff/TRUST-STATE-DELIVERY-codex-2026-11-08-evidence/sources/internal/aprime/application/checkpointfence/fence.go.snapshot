// Package checkpointfence fences local consumer use against a fresh independent
// exact head. It owns authority/local-store ports, not DB drivers, TLS credentials,
// private keys or filesystem operations. Uncertainty never grants a result.
package checkpointfence

import (
	"context"
	"errors"
	"math"
	"regexp"
	"time"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// ErrFence refuses stale, foreign, unavailable or unconfirmed independent state.
var ErrFence = errors.New("independent checkpoint floor rejected or unavailable")
var id = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)

// Record is untrusted authority data. Identity and exact body digest must match
// external pins; root signatures remain application checks, not DB labels.
type Record struct {
	ServiceID, IncarnationID string
	Floor                    current.Floor
	Head                     current.Head
}

// Pin fixes an independently registered authority and enrollment. Minimum is
// still an external lower bound; its old value never substitutes for fresh Read.
type Pin struct {
	ServiceID, IncarnationID string
	Minimum                  current.Floor
}

// Authority reads from the pinned primary and atomically commits an exact CAS.
// No method resets enrollment or retries an uncertain write. Returned bytes are
// supplied only after confirmed COMMIT. Writer and recovery roles differ in SQL.
type Authority interface {
	Read(context.Context) (Record, error)
	Advance(context.Context, current.Floor, current.Head) (Record, error)
}

// Local is the preprovisioned cross-process cache. Restore only rolls the same
// enrollment forward or reconfirms identical bytes; missing state never starts.
type Local interface {
	current.Store
	Restore(context.Context, func(context.Context, current.Head) (current.Head, error)) (current.Head, error)
}

// Codec is the existing canonical head/hash contract plus bounded wire encoding.
// Encoding is not signature verification or a persistence acknowledgement.
type Codec interface {
	current.Codec
	EncodeHead(current.Head) ([]byte, error)
	DecodeHead([]byte) (current.Head, error)
}

// Validator authenticates historical checkpoint identity/envelopes before
// recovery. It gives no freshness, outcome or CI clearance for the recovered head.
type Validator interface {
	InspectCheckpoint(context.Context, current.Head) (current.Receipt, error)
}

// Store implements current.Store with mandatory fresh authority equality. Local
// flock is held through remote read, actual core callback, remote commit and local
// fsync. Remote commits first so a local rollback cannot undo an accepted floor.
type Store struct {
	local  Local
	remote Authority
	codec  Codec
	pin    Pin
}

// New constructs a fence without I/O; authentication/primary and scope must be
// enforced by the authority adapter and checked again against these external pins.
func New(local Local, remote Authority, codec Codec, pin Pin) (*Store, error) {
	if local == nil || remote == nil || codec == nil || !id.MatchString(pin.ServiceID) || !id.MatchString(pin.IncarnationID) || !id.MatchString(pin.Minimum.CheckpointID) || !id.MatchString(pin.Minimum.EnrollmentID) || pin.Minimum.Sequence < 1 || pin.Minimum.Digest == "" {
		return nil, ErrFence
	}
	return &Store{local, remote, codec, pin}, nil
}

// Update refuses any cache/authority mismatch, commits remote CAS before local
// persistence, and verifies exact replies and fresh authority after persistence.
// Failure may leave authority ahead; only explicit recovery can bridge that gap.
func (s *Store) Update(ctx context.Context, change func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	if s == nil || change == nil || ctx.Err() != nil {
		return current.Head{}, ErrFence
	}
	var desired current.Floor
	saved, err := s.local.Update(ctx, func(ctx context.Context, old current.Head) (current.Head, error) {
		r, err := s.read(ctx)
		if err != nil || !s.matches(old, r.Floor) {
			return current.Head{}, ErrFence
		}
		next, err := change(ctx, old)
		if err != nil {
			return current.Head{}, err
		}
		if !forward(old, next) || next.Sequence != old.Sequence+1 {
			return current.Head{}, ErrFence
		}
		d, err := s.codec.HeadDigest(next)
		if err != nil {
			return current.Head{}, ErrFence
		}
		desired = current.Floor{CheckpointID: next.CheckpointID, EnrollmentID: next.EnrollmentID, Sequence: next.Sequence, Digest: d}
		committed, err := s.remote.Advance(ctx, r.Floor, next)
		if err != nil || s.valid(committed) != nil || committed.Floor != desired || !s.matches(next, committed.Floor) {
			return current.Head{}, ErrFence
		}
		return next, nil
	})
	if err != nil || ctx.Err() != nil || !s.matches(saved, desired) {
		return current.Head{}, ErrFence
	}
	confirmed, err := s.read(ctx)
	if err != nil || confirmed.Floor != desired {
		return current.Head{}, ErrFence
	}
	return saved, nil
}

// Recover uses a separate read-only authority identity to authenticate and copy
// the current retained head forward. There is no CAS, root restoration, implicit
// initialization or rollback. The core validator checks actual root signatures.
func (s *Store) Recover(ctx context.Context, v Validator) (current.Receipt, error) {
	if s == nil || v == nil || ctx.Err() != nil {
		return current.Receipt{}, ErrFence
	}
	var desired current.Floor
	saved, err := s.local.Restore(ctx, func(ctx context.Context, old current.Head) (current.Head, error) {
		r, err := s.read(ctx)
		if err != nil || !forward(old, r.Head) || old.Sequence == r.Head.Sequence && !s.matches(old, r.Floor) {
			return current.Head{}, ErrFence
		}
		verified, err := v.InspectCheckpoint(ctx, r.Head)
		if err != nil || verified.Floor != r.Floor {
			return current.Head{}, ErrFence
		}
		desired = r.Floor
		return r.Head, nil
	})
	if err != nil || ctx.Err() != nil || !s.matches(saved, desired) {
		return current.Receipt{}, ErrFence
	}
	r, err := s.read(ctx)
	if err != nil || r.Floor != desired {
		return current.Receipt{}, ErrFence
	}
	receipt, err := v.InspectCheckpoint(ctx, saved)
	if err != nil || receipt.Floor != desired {
		return current.Receipt{}, ErrFence
	}
	return receipt, nil
}

func (s *Store) read(ctx context.Context) (Record, error) {
	r, err := s.remote.Read(ctx)
	if err != nil || s.valid(r) != nil {
		return Record{}, ErrFence
	}
	return r, nil
}
func (s *Store) valid(r Record) error {
	p := s.pin
	if r.ServiceID != p.ServiceID || r.IncarnationID != p.IncarnationID || r.Floor.CheckpointID != p.Minimum.CheckpointID || r.Floor.EnrollmentID != p.Minimum.EnrollmentID || r.Floor.Sequence < p.Minimum.Sequence || r.Floor.Sequence == p.Minimum.Sequence && r.Floor.Digest != p.Minimum.Digest || !s.matches(r.Head, r.Floor) {
		return ErrFence
	}
	return nil
}
func (s *Store) matches(h current.Head, f current.Floor) bool {
	d, err := s.codec.HeadDigest(h)
	return err == nil && h.Version == current.Version && h.CheckpointID == f.CheckpointID && h.EnrollmentID == f.EnrollmentID && h.Sequence == f.Sequence && h.Sequence > 0 && h.Sequence < math.MaxInt64 && d == f.Digest && !h.CheckedAt.Equal(time.Time{})
}
func forward(a, b current.Head) bool {
	return a.Version == current.Version && a.Version == b.Version && a.CheckpointID == b.CheckpointID && a.EnrollmentID == b.EnrollmentID && a.Sequence > 0 && a.Sequence < math.MaxInt64 && b.Sequence >= a.Sequence && b.Sequence < math.MaxInt64 && !a.CheckedAt.IsZero() && !b.CheckedAt.Before(a.CheckedAt)
}
