package observationstore

import (
	"context"
	"encoding/json"
	"time"

	"github.com/jackc/pgx/v5"
	selection "pipeline-tool/internal/aprime/application/observationselection"
)

// LoadSelection takes a scoped statement snapshot of current evidence and CAS
// pins. The caller must re-verify under CommitSelection; this read grants no write.
func (s *Store) LoadSelection(ctx context.Context, attempt string) (selection.Snapshot, error) {
	var wire struct {
		Current        currentWire
		Conditions     selection.Conditions
		TemplateDigest string
	}
	if err := s.queryBounded(ctx, "SELECT pipeline_api.load_observation_selection($1::uuid)", &wire, 3<<20, attempt); err != nil || len(wire.Current.ResponseBody) == 0 || len(wire.Current.ResponseBody) > 1048576 {
		return selection.Snapshot{}, ErrStore
	}
	return selection.Snapshot{Current: wire.Current.current(), Conditions: wire.Conditions, TemplateDigest: wire.TemplateDigest}, nil
}

// CommitSelection starts READ COMMITTED, reloads locked evidence/trust/parents,
// invokes actual application verification, records metadata and confirms COMMIT.
// An error/lost acknowledgement returns no receipt; no retry or terminal write.
func (s *Store) CommitSelection(ctx context.Context, e selection.Expected, b selection.Binding, validate func(context.Context, selection.Snapshot) error) (selection.Receipt, error) {
	if s == nil || s.conn == nil || validate == nil {
		return selection.Receipt{}, ErrStore
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return selection.Receipt{}, ErrStore
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	snapshot, err := s.LoadSelection(ctx, e.Work.AttemptID)
	if err != nil {
		return selection.Receipt{}, err
	}
	if err = validate(ctx, snapshot); err != nil {
		return selection.Receipt{}, err
	}
	command, err := json.Marshal(struct {
		Binding    selection.Binding
		Conditions selection.Conditions
	}{b, e.Conditions})
	if err != nil {
		return selection.Receipt{}, ErrStore
	}
	var receipt selection.Receipt
	if err = s.query(ctx, "SELECT pipeline_api.record_observation_selection($1::uuid,$2::jsonb)", &receipt, e.Work.AttemptID, string(command)); err != nil {
		return selection.Receipt{}, err
	}
	if receipt.SelectionID != b.SelectionID || receipt.Kind != selection.Kind || receipt.VerificationID != b.VerificationID || receipt.Round != b.Round || receipt.Version != e.Conditions.SelectionVersion+1 || receipt.RecordedAt.IsZero() || ctx.Err() != nil {
		return selection.Receipt{}, ErrStore
	}
	if err = tx.Commit(ctx); err != nil {
		return selection.Receipt{}, ErrStore
	}
	receipt.RecordedAt = receipt.RecordedAt.UTC()
	return receipt, nil
}

// RecordedSelection is historical metadata for recovery, not a current proof.
// ReadSelection never asserts that its bytes still qualify after supersession.
type RecordedSelection struct {
	Binding    selection.Binding
	Conditions selection.Conditions
	Version    int64
	RecordedAt time.Time
}

// ReadSelection queries one stable ID through a scoped Controller gateway.
// Missing/error gives no record and is not proof that an in-flight COMMIT failed.
func (s *Store) ReadSelection(ctx context.Context, id string) (RecordedSelection, error) {
	var result RecordedSelection
	if err := s.query(ctx, "SELECT pipeline_api.read_observation_selection($1::uuid)", &result, id); err != nil {
		return RecordedSelection{}, err
	}
	return result, nil
}
