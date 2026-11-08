package observationstore

import (
	"context"
	"encoding/json"
	"time"

	"github.com/jackc/pgx/v5"
	absence "pipeline-tool/internal/aprime/application/absencefinalization"
	selection "pipeline-tool/internal/aprime/application/observationselection"
)

// LoadAbsenceFinalization reads the exact current selection and locked live
// context. Its statement snapshot grants no permission after locks are released.
func (s *Store) LoadAbsenceFinalization(ctx context.Context, attempt, id string) (absence.Snapshot, error) {
	var wire struct {
		Selected selection.Recorded
		Live     struct {
			Current        currentWire
			Conditions     selection.Conditions
			TemplateDigest string
		}
	}
	if err := s.queryBounded(ctx, "SELECT pipeline_api.load_observed_absence_finalization($1::uuid,$2::uuid)", &wire, 3<<20, attempt, id); err != nil || len(wire.Live.Current.ResponseBody) == 0 || len(wire.Live.Current.ResponseBody) > 1048576 {
		return absence.Snapshot{}, ErrStore
	}
	return absence.Snapshot{Selected: wire.Selected, Live: selection.Snapshot{Current: wire.Live.Current.current(), Conditions: wire.Live.Conditions, TemplateDigest: wire.Live.TemplateDigest}}, nil
}

// CommitAbsenceFinalization reloads RC locked context, invokes actual application
// verification, records its current signature check, then writes terminal state,
// journal/projection and both qualified/selected proofs. It confirms COMMIT once;
// failed/uncertain acknowledgement returns no receipt and never retries an Effect.
func (s *Store) CommitAbsenceFinalization(ctx context.Context, e absence.Expected, b selection.Binding, verify func(context.Context, absence.Snapshot) error) (absence.Receipt, error) {
	if s == nil || s.conn == nil || verify == nil {
		return absence.Receipt{}, ErrStore
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return absence.Receipt{}, ErrStore
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	snapshot, err := s.LoadAbsenceFinalization(ctx, e.Work.AttemptID, e.SelectionID)
	if err != nil {
		return absence.Receipt{}, err
	}
	if err = verify(ctx, snapshot); err != nil {
		return absence.Receipt{}, err
	}
	// Only after the cryptographic callback succeeds. The terminal gateway reuses
	// an exact current valid check or records this assertion in the same COMMIT.
	command, err := json.Marshal(struct {
		CommandID, SelectionID string
		Binding                selection.Binding
		Conditions             selection.Conditions
	}{e.CommandID, e.SelectionID, b, e.Conditions})
	if err != nil {
		return absence.Receipt{}, ErrStore
	}
	var receipt absence.Receipt
	if err = s.query(ctx, "SELECT pipeline_api.finalize_observed_absence($1::uuid,$2::jsonb)", &receipt, e.Work.AttemptID, string(command)); err != nil {
		return absence.Receipt{}, err
	}
	if receipt.CommandID != e.CommandID || receipt.SelectionID != e.SelectionID || receipt.VerificationID != b.VerificationID || receipt.State != absence.State || receipt.Version != e.Conditions.AttemptVersion+1 || receipt.OperationVersion < e.Conditions.OperationVersion || receipt.FinalizedAt.IsZero() || ctx.Err() != nil {
		return absence.Receipt{}, ErrStore
	}
	if err = tx.Commit(ctx); err != nil {
		return absence.Receipt{}, ErrStore
	}
	receipt.FinalizedAt = receipt.FinalizedAt.UTC()
	return receipt, nil
}

// AbsenceCompletion is historical proof metadata for stable-ID recovery and a
// future external verifier. Reading it performs no current cryptographic check.
type AbsenceCompletion struct {
	CommandID, SelectionID, VerificationID, State string
	Version, SelectionVersion                     int64
	FinalizedAt                                   time.Time
	Binding                                       selection.Binding
	Conditions                                    selection.Conditions
}

// ReadAbsenceFinalization returns scoped historical metadata after e.g. a lost
// COMMIT reply. Missing is not proof that an in-flight transaction cannot commit.
func (s *Store) ReadAbsenceFinalization(ctx context.Context, id string) (AbsenceCompletion, error) {
	var result AbsenceCompletion
	if err := s.query(ctx, "SELECT pipeline_api.read_observed_absence_finalization($1::uuid)", &result, id); err != nil {
		return AbsenceCompletion{}, err
	}
	return result, nil
}
