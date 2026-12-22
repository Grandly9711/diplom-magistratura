// Package attemptreader implements historical Attempt reads through
// database/sql. The composition root supplies an authenticated PostgreSQL pool;
// the adapter never selects credentials, enrolls records or grants dispatch.
package attemptreader

import (
	"context"
	"database/sql"
	"fmt"
	"math"
	"strings"

	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	app "pipeline-tool/internal/aprime/application"
)

const loadSQL = `SELECT read_api.load_attempt_document(
$1::uuid,$2::integer,$3::integer,$4::uuid,$5::uuid,$6::uuid,
$7::text,$8::bigint,$9::uuid,$10::uuid,$11::uuid)`

// Reader owns no pool lifecycle. New pins a store; each Load starts its own
// read-only READ COMMITTED transaction and performs one parameterized business
// SELECT. SQL authorizes the real LOGIN and full current key. No caller-owned
// transaction, cached snapshot, credential argument or retry loop is accepted.
type Reader struct {
	db       *sql.DB
	expected app.StoreIdentity
}

var _ app.AttemptReader = (*Reader)(nil)

// New wires a reader without I/O. The caller configures/owns the pool, including
// TLS, primary endpoint and LOGIN; SQL independently refuses replica/wrong
// profile/authority. This SQL prototype uses canonical lowercase UUID keys and
// PostgreSQL integer versions; opaque domain refs are never remapped to UUIDs.
func New(db *sql.DB, expected app.StoreIdentity) (*Reader, error) {
	if db == nil || !validStore(expected) {
		return nil, app.ErrConfiguration
	}
	return &Reader{db: db, expected: expected}, nil
}

// LoadAttempt returns checked historical work under the current authorized key,
// including after claim expiry or Operation/gate closure. SQL resolves the
// registered physical parent; the caller supplies no GateKey or AttemptID.
// The existing strict codec replays all journal entries and compares projection;
// AttemptQueryService then checks the full key, Plan, placement and intent.
// Any observed error, including COMMIT/cancellation, returns zero, without retry.
// The pool driver may retry acquisition/Begin before the business query. No
// referenced proof, signature or finalization receipt is verified by this read.
func (r *Reader) LoadAttempt(ctx context.Context, key app.AttemptKey) (app.AttemptSnapshot, error) {
	zero := app.AttemptSnapshot{}
	if r == nil || r.db == nil || !validStore(r.expected) {
		return zero, app.ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	if key.Store != r.expected {
		return zero, app.ErrStoreIdentity
	}
	for _, value := range []string{key.Scope.ControlDomainID, key.Scope.PlacementID, key.Scope.CoordinationID,
		key.Identity.OperationID, key.Identity.EffectID, key.Identity.PlanID} {
		if !canonicalUUID(value) {
			return zero, app.ErrRequest
		}
	}
	if key.WorkerID == "" || strings.TrimSpace(key.WorkerID) != key.WorkerID || key.Epoch <= 0 {
		return zero, app.ErrRequest
	}
	tx, err := r.db.BeginTx(ctx, &sql.TxOptions{Isolation: sql.LevelReadCommitted, ReadOnly: true})
	if err != nil {
		return zero, fmt.Errorf("attempt read begin: %w", err)
	}
	defer tx.Rollback()
	rows, err := tx.QueryContext(ctx, loadSQL, key.Store.UUID, key.Store.SchemaVersion, key.Store.CanonicalizationVersion,
		key.Scope.ControlDomainID, key.Scope.PlacementID, key.Scope.CoordinationID,
		key.WorkerID, key.Epoch, key.Identity.OperationID, key.Identity.EffectID, key.Identity.PlanID)
	if err != nil {
		return zero, fmt.Errorf("attempt read query: %w", err)
	}
	defer rows.Close()
	if !rows.Next() {
		if err := rows.Err(); err != nil {
			return zero, fmt.Errorf("attempt read rows: %w", err)
		}
		return zero, sql.ErrNoRows
	}
	var data []byte
	if err := rows.Scan(&data); err != nil {
		return zero, fmt.Errorf("attempt read scan: %w", err)
	}
	if rows.Next() || rows.NextResultSet() {
		return zero, fmt.Errorf("attempt read cardinality: %w", app.ErrSnapshot)
	}
	if err := rows.Err(); err != nil {
		return zero, fmt.Errorf("attempt read rows: %w", err)
	}
	if err := rows.Close(); err != nil {
		return zero, fmt.Errorf("attempt read close: %w", err)
	}
	snapshot, err := finalizationcodec.Decode(data)
	if err != nil {
		return zero, err
	}
	if snapshot.Record != (app.WitnessFinalizationRecord{}) {
		return zero, fmt.Errorf("attempt read unexpected completion: %w", app.ErrSnapshot)
	}
	// The ID is only a nonempty selector for local context validation. Presence
	// is discarded; LoadAttempt returns the complete Effect, without a selected
	// Attempt and without another database call or Gate proof.
	q, err := app.NewAttemptQueryService(materialized{snapshot.Work}, r.expected)
	if err != nil {
		return zero, err
	}
	checked, err := q.ReadAttempt(ctx, key, key.Identity.EffectID)
	if err != nil {
		return zero, err
	}
	if err := tx.Commit(); err != nil {
		return zero, fmt.Errorf("attempt read finish: %w", err)
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	return checked.Snapshot, nil
}

// materialized holds the decoded historical Attempt while Reader applies the same
// application-level checks used for other persistence backends. Its snapshot belongs to
// the one lookup already performed by the surrounding transaction.
type materialized struct {
	snapshot app.AttemptSnapshot
}

// LoadAttempt supplies the already selected snapshot to the application validator. The
// outer Reader has scoped the database query and will decide whether the read transaction
// can commit.
func (m materialized) LoadAttempt(context.Context, app.AttemptKey) (app.AttemptSnapshot, error) {
	return m.snapshot, nil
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
