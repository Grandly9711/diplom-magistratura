// Package observationstore keeps the v2 publisher on distinct SQL gateways.
package observationstore

import (
	"context"
	"slices"
	"time"

	"github.com/jackc/pgx/v5"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// PodTrustState exposes only 029's separate source/stream/publisher enrollment.
// Construct it around one dedicated mTLS connection; it supplies no legacy v1
// fallback, source mutation, enrollment or signing capability.
type PodTrustState struct{ Store *Store }

// trustStateTransaction holds source-before-stream RC locks for a callback and
// optional write. A missing/uncertain COMMIT returns zero even if effects persisted.
func (s *PodTrustState) trustStateTransaction(ctx context.Context, sid string, action func(pub.Snapshot) (pub.Snapshot, error)) (pub.Snapshot, error) {
	if s == nil || s.Store == nil || s.Store.conn == nil || action == nil {
		return pub.Snapshot{}, ErrStore
	}
	tx, err := s.Store.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return pub.Snapshot{}, ErrStore
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	var v pub.Snapshot
	if s.Store.queryBounded(ctx, "SELECT pipeline_api.load_pod_trust_state_publication($1::uuid)", &v, 65536, sid) != nil {
		return pub.Snapshot{}, ErrStore
	}
	v, err = action(v)
	if err != nil || ctx.Err() != nil {
		return pub.Snapshot{}, ErrStore
	}
	if tx.Commit(ctx) != nil {
		return pub.Snapshot{}, ErrStore
	}
	return v, nil
}

// FreezeTrustState persists v2-enrolled one exact source-bound payload after application
// root/delegation checks. Confirmed COMMIT is required before returning to signer.
func (s *PodTrustState) FreezeTrustState(ctx context.Context, sid string, check func(context.Context, pub.Snapshot) ([]byte, string, error)) (pub.Snapshot, error) {
	if check == nil {
		return pub.Snapshot{}, ErrStore
	}
	return s.trustStateTransaction(ctx, sid, func(v pub.Snapshot) (pub.Snapshot, error) {
		payload, digest, err := check(ctx, v)
		if err != nil {
			return pub.Snapshot{}, err
		}
		var saved pub.Snapshot
		if s.Store.queryBounded(ctx, "SELECT pipeline_api.freeze_pod_trust_state($1::uuid,$2::bytea,$3::text)", &saved, 65536, sid, payload, digest) != nil || saved.Revision != v.Revision || !slices.Equal(saved.Payload, payload) || saved.PayloadDigest != digest {
			return pub.Snapshot{}, ErrStore
		}
		return saved, nil
	})
}

// AcceptTrustState reacquires v2-enrolled current source locks after signing. Actual root
// verification runs before SQL accepts metadata; saved bytes are immutable.
func (s *PodTrustState) AcceptTrustState(ctx context.Context, sid string, envelope []byte, digest string, check func(context.Context, pub.Snapshot) error) (pub.Snapshot, error) {
	if check == nil {
		return pub.Snapshot{}, ErrStore
	}
	envelope = slices.Clone(envelope)
	return s.trustStateTransaction(ctx, sid, func(v pub.Snapshot) (pub.Snapshot, error) {
		if check(ctx, v) != nil {
			return pub.Snapshot{}, ErrStore
		}
		var saved pub.Snapshot
		if s.Store.queryBounded(ctx, "SELECT pipeline_api.accept_pod_trust_state($1::uuid,$2::bytea,$3::text)", &saved, 65536, sid, envelope, digest) != nil || saved.Revision != v.Revision || !slices.Equal(saved.Envelope, envelope) || saved.EnvelopeDigest != digest {
			return pub.Snapshot{}, ErrStore
		}
		return saved, nil
	})
}

// DeliverTrustState requires v2-enrolled an accepted current envelope and holds source
// locks through actual verification/file installation. A later event waits;
// failed/lost COMMIT returns no success even if the deny file was installed.
func (s *PodTrustState) DeliverTrustState(ctx context.Context, sid string, install func(context.Context, pub.Snapshot) error) (pub.Snapshot, error) {
	if install == nil {
		return pub.Snapshot{}, ErrStore
	}
	return s.trustStateTransaction(ctx, sid, func(v pub.Snapshot) (pub.Snapshot, error) {
		if len(v.Envelope) == 0 || install(ctx, v) != nil {
			return pub.Snapshot{}, ErrStore
		}
		// Refresh DB expiry under the same locks after filesystem I/O.
		var current pub.Snapshot
		if s.Store.queryBounded(ctx, "SELECT pipeline_api.load_pod_trust_state_publication($1::uuid)", &current, 65536, sid) != nil || current.Revision != v.Revision || !slices.Equal(current.Envelope, v.Envelope) {
			return pub.Snapshot{}, ErrStore
		}
		return current, nil
	})
}
