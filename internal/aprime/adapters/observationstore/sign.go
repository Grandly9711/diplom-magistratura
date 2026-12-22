package observationstore

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"time"

	"github.com/jackc/pgx/v5"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	signing "pipeline-tool/internal/aprime/application/outcomesign"
)

// signingWire carries the absence proof, authority registry and issue time together with
// the frozen payload, existing envelope and signing-round counters. These fields let the
// signing service recheck the recorded context and distinguish recovery from a new
// signing round.
type signingWire struct {
	Context struct {
		Proof    freezeProofWire
		Registry freeze.Registry
		IssuedAt time.Time
	}
	Frozen                  freeze.FrozenPayload
	Envelope                []byte
	RoundsUsed, RoundsLimit int64
}

func (w signingWire) snapshot() (signing.Snapshot, error) {
	p, err := w.Context.Proof.proof()
	if err != nil {
		return signing.Snapshot{}, err
	}
	if len(w.Frozen.Payload) == 0 || len(w.Frozen.Payload) > freeze.MaxPayloadBytes || len(w.Envelope) > 2<<20 {
		return signing.Snapshot{}, ErrStore
	}
	return signing.Snapshot{Context: freeze.Snapshot{Proof: p, Registry: w.Context.Registry, IssuedAt: w.Context.IssuedAt.UTC()}, Frozen: w.Frozen, Envelope: w.Envelope, RoundsUsed: w.RoundsUsed, RoundsLimit: w.RoundsLimit}, nil
}
func (s *Store) loadSigning(ctx context.Context, e signing.Expected, authority string, completion bool) (signing.Snapshot, error) {
	var w signingWire
	var err error
	if completion {
		err = s.queryBounded(ctx, "SELECT pipeline_api.load_outcome_signature_completion($1::uuid,$2::uuid,$3::uuid)", &w, 5<<20, e.Outcome.FinalizationID, e.CommandID, authority)
	} else {
		err = s.queryBounded(ctx, "SELECT pipeline_api.load_outcome_signing($1::uuid,$2::uuid)", &w, 5<<20, e.Outcome.FinalizationID, authority)
	}
	if err != nil {
		return signing.Snapshot{}, err
	}
	return w.snapshot()
}

// BeginOutcomeSigning verifies under RC locks, then commits a new marker and
// two-contact charge before returning New=true. A duplicate/lost marker COMMIT
// returns no grant. Existing accepted data is verified by check, with no charge.
func (s *Store) BeginOutcomeSigning(ctx context.Context, e signing.Expected, authority string, check func(context.Context, signing.Snapshot) error) (signing.Start, error) {
	if s == nil || s.conn == nil || check == nil {
		return signing.Start{}, ErrStore
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return signing.Start{}, ErrStore
	}
	defer signingRollback(tx)
	snapshot, err := s.loadSigning(ctx, e, authority, false)
	if err != nil {
		return signing.Start{}, err
	}
	if err = check(ctx, snapshot); err != nil {
		return signing.Start{}, err
	}
	var start signing.Start
	if err = s.queryBounded(ctx, "SELECT pipeline_api.begin_outcome_signature($1::uuid,$2::uuid,$3::uuid)", &start, 3<<20, e.Outcome.FinalizationID, e.CommandID, authority); err != nil {
		return signing.Start{}, err
	}
	if start.CommandID != e.CommandID || (start.New && len(start.Envelope) > 0) || (!start.New && len(start.Envelope) == 0) || ctx.Err() != nil {
		return signing.Start{}, ErrStore
	}
	if tx.Commit(ctx) != nil {
		return signing.Start{}, ErrStore
	}
	return start, nil
}

// CompleteOutcomeSigning holds current proof/authority and marker locks while
// run performs the bounded provider sequence. Refresh re-reads DB time and exact
// context in the SAME transaction for post-TLS/pre-write and post-KMS checks.
// Acceptance+audit commit once; error returns no envelope, leaving prior charges.
func (s *Store) CompleteOutcomeSigning(ctx context.Context, e signing.Expected, authority string, run func(context.Context, signing.Snapshot, func(context.Context) (signing.Snapshot, error)) ([]byte, error)) (signing.Result, error) {
	if s == nil || s.conn == nil || run == nil {
		return signing.Result{}, ErrStore
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return signing.Result{}, ErrStore
	}
	defer signingRollback(tx)
	snapshot, err := s.loadSigning(ctx, e, authority, true)
	if err != nil {
		return signing.Result{}, err
	}
	envelope, err := run(ctx, snapshot, func(call context.Context) (signing.Snapshot, error) { return s.loadSigning(call, e, authority, true) })
	if err != nil {
		return signing.Result{}, err
	}
	if len(envelope) == 0 || len(envelope) > 2<<20 || ctx.Err() != nil {
		return signing.Result{}, ErrStore
	}
	var result signing.Result
	if err = s.queryBounded(ctx, "SELECT pipeline_api.accept_outcome_envelope($1::uuid,$2::uuid,$3::uuid,$4::bytea,$5::text)", &result, 3<<20, e.Outcome.FinalizationID, e.CommandID, authority, envelope, envelopeHash(envelope)); err != nil {
		return signing.Result{}, err
	}
	if result.AttemptID != e.Outcome.Work.AttemptID || result.PayloadDigest != snapshot.Frozen.PayloadDigest || result.EnvelopeDigest != envelopeHash(result.Envelope) || len(result.Envelope) == 0 || len(result.Envelope) > 2<<20 || result.StoredAt.IsZero() || (!result.Replayed && result.CommandID != e.CommandID) || ctx.Err() != nil {
		return signing.Result{}, ErrStore
	}
	if tx.Commit(ctx) != nil {
		return signing.Result{}, ErrStore
	}
	result.StoredAt = result.StoredAt.UTC()
	return result, nil
}
func signingRollback(tx pgx.Tx) {
	cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	_ = tx.Rollback(cleanup)
}
func envelopeHash(b []byte) string {
	h := sha256.Sum256(b)
	return "sha256:" + hex.EncodeToString(h[:])
}

// ReadOutcomeAttestation recovers exact historical envelope bytes by stable
// Attempt after uncertain COMMIT. It performs no current crypto/trust check and
// grants neither KMS contacts nor external CI success. Missing is inconclusive.
func (s *Store) ReadOutcomeAttestation(ctx context.Context, attempt string) (signing.Result, error) {
	var result signing.Result
	if err := s.queryBounded(ctx, "SELECT pipeline_api.read_outcome_attestation($1::uuid)", &result, 3<<20, attempt); err != nil {
		return signing.Result{}, err
	}
	return result, nil
}
