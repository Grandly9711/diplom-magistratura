package floorstore

import (
	"bytes"
	"context"
	"time"

	"github.com/jackc/pgx/v5"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// Read returns exact scoped primary data only after confirmed transaction COMMIT.
// There is no fallback, cached response or automatic retry after uncertainty.
func (s *Store) Read(ctx context.Context) (fence.Record, error) {
	if s == nil {
		return fence.Record{}, fence.ErrFence
	}
	p := s.pin
	q := "SELECT * FROM floor_api.read_head($1::uuid,$2::uuid,$3::uuid,$4::uuid)"
	if s.recovery {
		q = "SELECT * FROM floor_api.recover_head($1::uuid,$2::uuid,$3::uuid,$4::uuid)"
	}
	return s.query(ctx, q, p.ServiceID, p.IncarnationID, p.Minimum.CheckpointID, p.Minimum.EnrollmentID)
}

// Advance commits one exact canonical next head with previous sequence/digest
// CAS. It never enrolls/resets/refunds. A lost COMMIT returns zero even when the
// authority advanced; explicit read-only recovery must reconcile local state.
func (s *Store) Advance(ctx context.Context, old current.Floor, next current.Head) (fence.Record, error) {
	if s == nil || s.codec == nil || s.recovery {
		return fence.Record{}, fence.ErrFence
	}
	p := s.pin
	if old.CheckpointID != p.Minimum.CheckpointID || old.EnrollmentID != p.Minimum.EnrollmentID {
		return fence.Record{}, fence.ErrFence
	}
	b, err := s.codec.EncodeHead(next)
	if err != nil {
		return fence.Record{}, fence.ErrFence
	}
	return s.query(ctx, "SELECT * FROM floor_api.advance_head($1::uuid,$2::uuid,$3::uuid,$4::uuid,$5::bigint,$6::text,$7::bytea,$8::text)", p.ServiceID, p.IncarnationID, old.CheckpointID, old.EnrollmentID, old.Sequence, old.Digest, b, s.codec.Digest(b))
}

func (s *Store) query(ctx context.Context, statement string, args ...any) (fence.Record, error) {
	if s == nil || s.conn == nil || s.codec == nil {
		return fence.Record{}, fence.ErrFence
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return fence.Record{}, fence.ErrFence
	}
	defer func() {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(c)
	}()
	var r fence.Record
	var b []byte
	if tx.QueryRow(ctx, statement, args...).Scan(&r.ServiceID, &r.IncarnationID, &r.Floor.CheckpointID, &r.Floor.EnrollmentID, &r.Floor.Sequence, &r.Floor.Digest, &b) != nil || len(b) == 0 || len(b) > 65536 {
		return fence.Record{}, fence.ErrFence
	}
	r.Head, err = s.codec.DecodeHead(b)
	if err != nil {
		return fence.Record{}, fence.ErrFence
	}
	canonical, err := s.codec.EncodeHead(r.Head)
	if err != nil || !bytes.Equal(canonical, b) || s.codec.Digest(b) != r.Floor.Digest || r.Head.Sequence != r.Floor.Sequence || r.Head.CheckpointID != r.Floor.CheckpointID || r.Head.EnrollmentID != r.Floor.EnrollmentID || r.ServiceID != s.pin.ServiceID || r.IncarnationID != s.pin.IncarnationID || ctx.Err() != nil {
		return fence.Record{}, fence.ErrFence
	}
	if tx.Commit(ctx) != nil {
		return fence.Record{}, fence.ErrFence
	}
	return r, nil
}
