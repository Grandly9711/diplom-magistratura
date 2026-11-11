package dispatchfencestore

import (
	"context"
	"regexp"

	"github.com/jackc/pgx/v5"
	"pipeline-tool/internal/aprime/application/executor"
)

var journalDigest = regexp.MustCompile(`^sha256:[a-f0-9]{64}$`)

// advanceAnchor confirms the separate durable CAS before the journal transaction
// may commit. A committed mismatch latches the scope; uncertainty denies this
// attempt and deliberately leaves any divergent state for operator review.
func (s *Store) advanceAnchor(ctx context.Context, before, after string) error {
	if before == after || !journalDigest.MatchString(before) || !journalDigest.MatchString(after) {
		return executor.ErrDispatchJournal
	}
	conn, err := pgx.ConnectConfig(ctx, s.anchor.Copy())
	if err != nil {
		return executor.ErrDispatchJournal
	}
	defer closeConnection(conn)
	tx, err := conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted, AccessMode: pgx.ReadWrite})
	if err != nil {
		return executor.ErrDispatchJournal
	}
	var status string
	query := `SELECT dispatch_anchor_api.advance($1::uuid,$2::uuid,$3::uuid,$4::text,$5::text,$6::text)`
	args := []any{s.anchorID, s.pin.AuthorityID, s.pin.LineageID, s.pin.ScopeID, before, after}
	if s.continuity != nil {
		query = `SELECT dispatch_anchor_api.advance_recoverable($1::uuid,$2::uuid,$3::uuid,$4::text,$5::text,$6::text,$7::uuid,$8::text)`
		args = append(args, s.incarnation, s.instance)
	}
	err = tx.QueryRow(ctx, query, args...).Scan(&status)
	if err != nil || (status != "advanced" && status != "mismatch" && status != "halted") {
		return executor.ErrDispatchJournal
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return executor.ErrDispatchJournal
	}
	switch status {
	case "advanced":
		return nil
	case "mismatch":
		return executor.ErrDispatchRollback
	default:
		return executor.ErrDispatchJournal
	}
}
