// Package initialwriter records only the first Proposed attempt of an empty
// Effect through the experimental PostgreSQL initial API. The composition root
// supplies the authenticated pool; this package grants no dispatch authority.
package initialwriter

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"math"
	"strings"

	app "pipeline-tool/internal/aprime/application"
)

const commitSQL = `SELECT write_api.commit_initial_attempt(
$1::uuid,$2::integer,$3::integer,$4::uuid,$5::uuid,$6::uuid,
$7::uuid,$8::text,$9::bigint,$10::uuid,$11::uuid,$12::uuid,
$13::bigint,$14::bigint,$15::uuid)`

// ErrUnconfirmed means COMMIT was attempted without a confirmed successful
// result, or cancellation was observed after it. It includes known commit-time
// rejections conservatively. Reload/reconcile through a fresh authorized read;
// never interpret this error as proof of rollback or automatically retry it.
var ErrUnconfirmed = errors.New("initialwriter: commit result unconfirmed")

// Writer owns each write transaction, but never the supplied pool's lifecycle.
// It deliberately does not implement application.AttemptStore: retries and
// Advance are unsupported. SQL derives records and authenticates the real LOGIN.
type Writer struct {
	db       *sql.DB
	expected app.StoreIdentity
}

// New wires a writer without I/O. The caller pins store identity and owns LOGIN,
// TLS, primary routing and pool configuration. The prototype accepts canonical
// lowercase UUIDs without aliases and PostgreSQL integer version fields.
func New(db *sql.DB, expected app.StoreIdentity) (*Writer, error) {
	if db == nil || !validStore(expected) {
		return nil, app.ErrConfiguration
	}
	return &Writer{db: db, expected: expected}, nil
}

// CommitInitialAttempt starts a fresh READ COMMITTED READ WRITE transaction,
// fixes synchronous_commit=on and bounded prototype timeouts, invokes the SQL
// writer once and commits. It accepts no caller-owned transaction or state.
// Gate supplies the immutable physical parent absent from AttemptCommit; SQL
// checks membership. Nil confirms only this metadata commit, never permission
// to contact Kubernetes. All errors preserve their cause; none trigger a retry.
// database/sql may retry connection acquisition/Begin before the business call.
func (w *Writer) CommitInitialAttempt(ctx context.Context, gate app.GateKey, in app.AttemptCommit) error {
	if w == nil || w.db == nil || !validStore(w.expected) {
		return app.ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	k := in.Key
	if k.Store != w.expected || gate.Store != w.expected {
		return app.ErrStoreIdentity
	}
	for _, s := range []string{k.Scope.ControlDomainID, k.Scope.PlacementID, k.Scope.CoordinationID,
		string(gate.Cluster), k.Identity.OperationID, k.Identity.EffectID, k.Identity.PlanID, in.AttemptID} {
		if !canonicalUUID(s) {
			return app.ErrRequest
		}
	}
	if k.WorkerID == "" || strings.TrimSpace(k.WorkerID) != k.WorkerID || k.Epoch <= 0 ||
		in.ExpectedOperationVersion < 0 || in.ExpectedEffectVersion != 0 {
		return app.ErrRequest
	}
	tx, err := w.db.BeginTx(ctx, &sql.TxOptions{Isolation: sql.LevelReadCommitted, ReadOnly: false})
	if err != nil {
		return fmt.Errorf("initial write begin: %w", err)
	}
	defer tx.Rollback()
	// These fixed statements cannot be changed by the caller between the write
	// and COMMIT. The SQL deferred profile guard alone is not sealed enforcement.
	// pgx leaves ReadOnly:false at the LOGIN default; explicitly override it
	// before any data query, even when default_transaction_read_only is on.
	for _, setting := range []string{
		"SET TRANSACTION READ WRITE",
		"SET LOCAL synchronous_commit=on",
		"SET LOCAL lock_timeout='3s'",
		"SET LOCAL idle_in_transaction_session_timeout='10s'",
	} {
		if _, err := tx.ExecContext(ctx, setting); err != nil {
			return fmt.Errorf("initial write profile: %w", err)
		}
	}
	result, err := tx.ExecContext(ctx, commitSQL, k.Store.UUID, k.Store.SchemaVersion, k.Store.CanonicalizationVersion,
		k.Scope.ControlDomainID, k.Scope.PlacementID, k.Scope.CoordinationID, string(gate.Cluster), k.WorkerID, k.Epoch,
		k.Identity.OperationID, k.Identity.EffectID, k.Identity.PlanID, in.ExpectedOperationVersion, in.ExpectedEffectVersion, in.AttemptID)
	if err != nil {
		return fmt.Errorf("initial write call: %w", err)
	}
	n, err := result.RowsAffected()
	if err != nil {
		return fmt.Errorf("initial write command tag: %w", err)
	}
	if n != 1 {
		return fmt.Errorf("initial write command tag: expected one row, got %d", n)
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	if err := tx.Commit(); err != nil {
		return fmt.Errorf("initial write commit: %w: %w", ErrUnconfirmed, err)
	}
	if err := ctx.Err(); err != nil {
		return fmt.Errorf("initial write after commit: %w: %w", ErrUnconfirmed, err)
	}
	return nil
}

func validStore(s app.StoreIdentity) bool {
	return canonicalUUID(s.UUID) && s.SchemaVersion > 0 && s.SchemaVersion <= math.MaxInt32 &&
		s.CanonicalizationVersion > 0 && s.CanonicalizationVersion <= math.MaxInt32
}

func canonicalUUID(s string) bool {
	if len(s) != 36 {
		return false
	}
	for i, c := range s {
		if i == 8 || i == 13 || i == 18 || i == 23 {
			if c != '-' {
				return false
			}
		} else if !(c >= '0' && c <= '9' || c >= 'a' && c <= 'f') {
			return false
		}
	}
	return true
}
