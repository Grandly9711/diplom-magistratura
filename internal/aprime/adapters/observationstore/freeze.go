package observationstore

import (
	"context"
	"slices"
	"time"

	"github.com/jackc/pgx/v5"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	preparation "pipeline-tool/internal/aprime/application/outcomepreparation"
)

// freezeProofWire is the SQL representation of the evidence to freeze an absence outcome.
// It carries the preparation snapshot, the current witness round and the retained
// template bytes that must agree with the expected work.
type freezeProofWire struct {
	preparation.Snapshot
	Current  currentWire
	Template []byte
}

func (w freezeProofWire) proof() (preparation.Snapshot, error) {
	if len(w.Current.ResponseBody) == 0 || len(w.Current.ResponseBody) > 1048576 || len(w.Template) == 0 || len(w.Template) > 1048576 {
		return preparation.Snapshot{}, ErrStore
	}
	w.Snapshot.Current = w.Current.current()
	w.Context.Intent.Template = slices.Clone(w.Template)
	return w.Snapshot, nil
}

// LoadOutcomeFreeze reads one scoped RC proof/authority snapshot. The statement
// locks end at commit; Prepare never turns this read into a future signing grant.
func (s *Store) LoadOutcomeFreeze(ctx context.Context, finalization, authority string) (freeze.Snapshot, error) {
	var wire struct {
		Proof    freezeProofWire
		Registry freeze.Registry
		IssuedAt time.Time
	}
	if err := s.queryBounded(ctx, "SELECT pipeline_api.load_outcome_freeze($1::uuid,$2::uuid)", &wire, 5<<20, finalization, authority); err != nil {
		return freeze.Snapshot{}, err
	}
	proof, err := wire.Proof.proof()
	if err != nil {
		return freeze.Snapshot{}, err
	}
	return freeze.Snapshot{Proof: proof, Registry: wire.Registry, IssuedAt: wire.IssuedAt.UTC()}, nil
}

// CommitOutcomeFreeze reloads coherent proof and current authority under RC
// locks, invokes actual application verification, then inserts exact bytes and
// an audit event atomically. Equal replay returns historical bytes' metadata;
// conflict or failed/lost COMMIT returns no receipt. No KMS port exists here.
func (s *Store) CommitOutcomeFreeze(ctx context.Context, e freeze.Expected, authority string, check func(context.Context, freeze.Snapshot) (freeze.Candidate, error)) (freeze.Receipt, error) {
	if s == nil || s.conn == nil || check == nil {
		return freeze.Receipt{}, ErrStore
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return freeze.Receipt{}, ErrStore
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	snapshot, err := s.LoadOutcomeFreeze(ctx, e.Outcome.FinalizationID, authority)
	if err != nil {
		return freeze.Receipt{}, err
	}
	candidate, err := check(ctx, snapshot)
	if err != nil {
		return freeze.Receipt{}, err
	}
	var receipt freeze.Receipt
	if err = s.query(ctx, "SELECT pipeline_api.freeze_absence_outcome($1::uuid,$2::uuid,$3::uuid,$4::bytea,$5::text,$6::text)", &receipt, e.Outcome.FinalizationID, e.CommandID, authority, candidate.Payload, candidate.PayloadDigest, candidate.SigningInputDigest); err != nil {
		return freeze.Receipt{}, err
	}
	p := candidate.Authority.Policy
	if receipt.CommandID == "" || (!receipt.Replayed && receipt.CommandID != e.CommandID) || receipt.AttemptID != e.Outcome.Work.AttemptID || receipt.PayloadDigest != candidate.PayloadDigest || receipt.SigningInputDigest != candidate.SigningInputDigest || receipt.AuthorityID != p.AuthorityID || receipt.AuthorityEpoch != p.Epoch || receipt.AuthorityRevision != p.Revision || receipt.StoredAt.IsZero() || ctx.Err() != nil {
		return freeze.Receipt{}, ErrStore
	}
	if tx.Commit(ctx) != nil {
		return freeze.Receipt{}, ErrStore
	}
	receipt.StoredAt = receipt.StoredAt.UTC()
	return receipt, nil
}

// FrozenOutcome is unverified historical exact-byte recovery data. A future
// signing consumer must freshly authenticate its payload/proof/authority rather
// than treating this read, its hash fields or its saved time as permission.
type FrozenOutcome = freeze.FrozenPayload

// ReadFrozenOutcome looks up the stable Attempt after an uncertain COMMIT. It
// returns no current signature/freshness guarantee and never creates a retry.
// Missing is not evidence against an in-flight transaction's later commit.
func (s *Store) ReadFrozenOutcome(ctx context.Context, attempt string) (FrozenOutcome, error) {
	var result FrozenOutcome
	if err := s.queryBounded(ctx, "SELECT pipeline_api.read_frozen_outcome($1::uuid)", &result, 3<<20, attempt); err != nil || result.PayloadType != freeze.PayloadType || len(result.Payload) == 0 || len(result.Payload) > freeze.MaxPayloadBytes {
		return FrozenOutcome{}, ErrStore
	}
	return result, nil
}
