package observationstore

import (
	"context"
	"encoding/json"
	"time"

	"github.com/jackc/pgx/v5"
	selection "pipeline-tool/internal/aprime/application/podselection"
)

// PodSelectionStore owns a separate explicit connection for 025 selection
// transactions. Inspector authority/time uses another connection, never this
// active transaction. Runtime requires its own selector capability/enrollment.
type PodSelectionStore struct{ base *PodStore }

// ConnectPodSelection captures verified TLS paths and current primary store ID
// using the existing 024 clock gateway. No LOGIN or role is auto-enrolled.
func ConnectPodSelection(ctx context.Context, o Options, storeID string) (*PodSelectionStore, error) {
	base, err := ConnectPod(ctx, o, storeID)
	if err != nil {
		return nil, selection.ErrSelection
	}
	return &PodSelectionStore{base}, nil
}

// Close releases the one-shot recording connection without replaying any write.
func (s *PodSelectionStore) Close(ctx context.Context) error {
	if s == nil {
		return nil
	}
	return s.base.Close(ctx)
}

func normalizeSelection(snapshot *selection.Snapshot) {
	normalizePod(&snapshot.Current.Context)
	snapshot.Current.Receipt.ReceivedAt = snapshot.Current.Receipt.ReceivedAt.UTC()
	snapshot.LeaseUntil = snapshot.LeaseUntil.UTC()
}

// LoadPodSelection confirms one scoped current RC snapshot. Locks are released
// at COMMIT; preparation alone cannot authorize a later metadata recording.
func (s *PodSelectionStore) LoadPodSelection(ctx context.Context, attempt string) (selection.Snapshot, error) {
	var snapshot selection.Snapshot
	if s == nil || s.base == nil || s.base.queryPod(ctx, "SELECT pipeline_api.load_pod_selection($1::uuid)", &snapshot, attempt) != nil {
		return selection.Snapshot{}, selection.ErrSelection
	}
	normalizeSelection(&snapshot)
	return snapshot, nil
}

func selectionQuery(ctx context.Context, tx pgx.Tx, statement string, dst any, args ...any) error {
	var data []byte
	if tx.QueryRow(ctx, statement, args...).Scan(&data) != nil || len(data) == 0 || len(data) > 8<<20 || json.Unmarshal(data, dst) != nil || ctx.Err() != nil {
		return selection.ErrSelection
	}
	return nil
}

// CommitPodSelection loads a fresh context inside RC locks, calls the real
// application verifier, then records exact proof/CAS metadata atomically. Lost
// COMMIT returns zero even if persisted. No terminal writer or automatic retry.
func (s *PodSelectionStore) CommitPodSelection(ctx context.Context, e selection.Expected, b selection.Binding, verify func(context.Context, selection.Snapshot) error) (selection.Receipt, error) {
	if s == nil || s.base == nil || verify == nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	if _, err := s.base.Now(ctx); err != nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	tx, err := s.base.base.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	defer func() {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(c)
	}()
	var snapshot selection.Snapshot
	if selectionQuery(ctx, tx, "SELECT pipeline_api.load_pod_selection($1::uuid)", &snapshot, e.Pod.Work.AttemptID) != nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	normalizeSelection(&snapshot)
	if !s.base.certificates(snapshot.Current.Context.DatabaseNow) || verify(ctx, snapshot) != nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	command, err := json.Marshal(struct {
		Binding    selection.Binding
		Conditions selection.Conditions
	}{b, e.Conditions})
	if err != nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	var receipt selection.Receipt
	if selectionQuery(ctx, tx, "SELECT pipeline_api.record_pod_selection($1::uuid,$2::jsonb)", &receipt, e.Pod.Work.AttemptID, string(command)) != nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	var clock struct {
		StoreID     string
		DatabaseNow time.Time
	}
	if selectionQuery(ctx, tx, "SELECT pipeline_api.pod_clock()", &clock) != nil || clock.StoreID != s.base.storeID || !s.base.certificates(clock.DatabaseNow) || !clock.DatabaseNow.Before(b.ValidUntil) || receipt.SelectionID != e.SelectionID || receipt.Kind != selection.Kind || receipt.VerificationID != b.VerificationID || receipt.Version != e.Conditions.SelectionVersion+1 || receipt.RecordedAt.Before(snapshot.Current.Context.DatabaseNow) || clock.DatabaseNow.Before(receipt.RecordedAt) {
		return selection.Receipt{}, selection.ErrSelection
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	if _, err = s.base.Now(ctx); err != nil {
		return selection.Receipt{}, selection.ErrSelection
	}
	receipt.RecordedAt = receipt.RecordedAt.UTC()
	return receipt, nil
}

// ReadPodSelection recovers scoped historical metadata by stable ID, including
// after proof expiry/revocation. It does not authenticate proof or authorize use.
func (s *PodSelectionStore) ReadPodSelection(ctx context.Context, id string) (selection.Recorded, error) {
	var recorded selection.Recorded
	if s == nil || s.base == nil || s.base.queryPod(ctx, "SELECT pipeline_api.read_pod_selection($1::uuid)", &recorded, id) != nil {
		return selection.Recorded{}, selection.ErrSelection
	}
	recorded.RecordedAt = recorded.RecordedAt.UTC()
	recorded.Binding.ValidUntil = recorded.Binding.ValidUntil.UTC()
	return recorded, nil
}
