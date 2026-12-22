// Package finalizationreader implements historical finalization reads through
// database/sql. The composition root supplies an authenticated PostgreSQL pool;
// the adapter never selects credentials, enrolls records or grants dispatch.
package finalizationreader

import (
	"context"
	"database/sql"
	"fmt"
	"math"
	"strings"

	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	app "pipeline-tool/internal/aprime/application"
)

const loadSQL = `SELECT read_api.load_finalization_document(
$1::uuid,$2::integer,$3::integer,$4::uuid,$5::uuid,$6::uuid,
$7::uuid,$8::text,$9::bigint,$10::uuid,$11::uuid,$12::uuid,$13::uuid)`

// Reader owns no pool lifecycle. New pins a store; each Load starts its own
// read-only READ COMMITTED transaction and performs one parameterized business
// SELECT. SQL authorizes the real LOGIN and full current key. No caller-owned
// transaction, cached snapshot, credential argument or retry loop is accepted.
type Reader struct {
	db       *sql.DB
	expected app.StoreIdentity
}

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

// LoadWitnessFinalization returns a detached, fully checked metadata snapshot,
// including after lease expiry or gate closure under the current authorized
// key. It never renews/claims or writes facts. A fresh transaction prevents old
// caller snapshots; the SQL function supplies consistent context/history.
// Decode/replay and existing application checks run before successful read-only
// COMMIT. Any observed error, including cancellation or COMMIT failure, returns
// zero. The adapter has no retry loop; database/sql may retry bad connections
// while acquiring/beginning a transaction, before the business SELECT. This
// verifies metadata, never a signature or proof's content.
func (r *Reader) LoadWitnessFinalization(ctx context.Context, key app.AttemptKey, gate app.GateKey, id string) (app.WitnessFinalizationSnapshot, error) {
	zero := app.WitnessFinalizationSnapshot{}
	if r == nil || r.db == nil || !validStore(r.expected) {
		return zero, app.ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	if key.Store != r.expected || gate.Store != r.expected {
		return zero, app.ErrStoreIdentity
	}
	for _, value := range []string{key.Scope.ControlDomainID, key.Scope.PlacementID, key.Scope.CoordinationID,
		string(gate.Cluster), key.Identity.OperationID, key.Identity.EffectID, key.Identity.PlanID, id} {
		if !canonicalUUID(value) {
			return zero, app.ErrRequest
		}
	}
	if key.WorkerID == "" || strings.TrimSpace(key.WorkerID) != key.WorkerID || key.Epoch <= 0 {
		return zero, app.ErrRequest
	}
	tx, err := r.db.BeginTx(ctx, &sql.TxOptions{Isolation: sql.LevelReadCommitted, ReadOnly: true})
	if err != nil {
		return zero, fmt.Errorf("finalization read begin: %w", err)
	}
	defer tx.Rollback()
	rows, err := tx.QueryContext(ctx, loadSQL, key.Store.UUID, key.Store.SchemaVersion, key.Store.CanonicalizationVersion,
		key.Scope.ControlDomainID, key.Scope.PlacementID, key.Scope.CoordinationID, string(gate.Cluster),
		key.WorkerID, key.Epoch, key.Identity.OperationID, key.Identity.EffectID, key.Identity.PlanID, id)
	if err != nil {
		return zero, fmt.Errorf("finalization read query: %w", err)
	}
	defer rows.Close()
	if !rows.Next() {
		if err := rows.Err(); err != nil {
			return zero, fmt.Errorf("finalization read rows: %w", err)
		}
		return zero, sql.ErrNoRows
	}
	var data []byte
	if err := rows.Scan(&data); err != nil {
		return zero, fmt.Errorf("finalization read scan: %w", err)
	}
	if rows.Next() || rows.NextResultSet() {
		return zero, fmt.Errorf("finalization read cardinality: %w", app.ErrSnapshot)
	}
	if err := rows.Err(); err != nil {
		return zero, fmt.Errorf("finalization read rows: %w", err)
	}
	if err := rows.Close(); err != nil {
		return zero, fmt.Errorf("finalization read close: %w", err)
	}
	snapshot, err := finalizationcodec.Decode(data)
	if err != nil {
		return zero, err
	}
	// Reuse the consumer's existing metadata checks over this materialized value,
	// not a second SQL read. The outer application may validate again; no policy
	// or proof semantics are duplicated in this adapter.
	q, err := app.NewWitnessFinalizationQueryService(materialized{snapshot}, r.expected)
	if err != nil {
		return zero, err
	}
	checked, err := q.ReadWitnessFinalization(ctx, key, gate, id)
	if err != nil {
		return zero, err
	}
	if err := tx.Commit(); err != nil {
		return zero, fmt.Errorf("finalization read finish: %w", err)
	}
	if err := ctx.Err(); err != nil {
		return zero, err
	}
	return checked.Snapshot, nil
}

// materialized gives the application validator access to the finalization snapshot just
// decoded from the database. The outer Reader retains ownership of the scoped lookup,
// transaction and error handling.
type materialized struct {
	snapshot app.WitnessFinalizationSnapshot
}

// LoadWitnessFinalization returns the captured metadata for in-memory validation. Calling
// it performs no further SQL query, signature verification or update to the stored
// finalization.
func (m materialized) LoadWitnessFinalization(context.Context, app.AttemptKey, app.GateKey, string) (app.WitnessFinalizationSnapshot, error) {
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
