package observationstore

import (
	"context"
	"encoding/json"
	"slices"
	"time"

	"github.com/jackc/pgx/v5"
	final "pipeline-tool/internal/aprime/application/podfinalization"
	selection "pipeline-tool/internal/aprime/application/podselection"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

// PodFinalizationStore owns a separate terminal transaction connection. Actual
// inspector/head/clock verification must use another connection. SQL enrolls
// the actual LOGIN/OID and requires the distinct finalizer capability.
type PodFinalizationStore struct{ base *PodStore }

// ConnectPodFinalization captures verified TLS paths/current primary store ID
// with no auto-enrollment, endpoint discovery or credential fallback.
func ConnectPodFinalization(ctx context.Context, o Options, storeID string) (*PodFinalizationStore, error) {
	base, err := ConnectPod(ctx, o, storeID)
	if err != nil {
		return nil, final.ErrFinalization
	}
	return &PodFinalizationStore{base}, nil
}

// Close releases the connection without replaying a command or terminal write.
func (s *PodFinalizationStore) Close(ctx context.Context) error {
	if s == nil {
		return nil
	}
	return s.base.Close(ctx)
}

// podFinalizationWire carries the database finalization snapshot and its separately
// encoded deployment template. The adapter reconstructs the template in the domain
// snapshot before the application checks the proof.
type podFinalizationWire struct {
	final.Snapshot
	Template []byte
}

func (w podFinalizationWire) snapshot() (final.Snapshot, error) {
	if len(w.Template) == 0 || len(w.Template) > 1<<20 {
		return final.Snapshot{}, final.ErrFinalization
	}
	normalizeSelection(&w.Live)
	w.Selected.RecordedAt = w.Selected.RecordedAt.UTC()
	w.Selected.Binding.ValidUntil = w.Selected.Binding.ValidUntil.UTC()
	w.Context.Intent.Template = slices.Clone(w.Template)
	return w.Snapshot, nil
}

// LoadPodFinalization confirms one scoped exact current selection/context read.
// Its released locks grant no terminal right without locked actual reassessment.
func (s *PodFinalizationStore) LoadPodFinalization(ctx context.Context, attempt, selection string) (final.Snapshot, error) {
	var wire podFinalizationWire
	if s == nil || s.base == nil || s.base.queryPod(ctx, "SELECT pipeline_api.load_pod_finalization($1::uuid,$2::uuid)", &wire, attempt, selection) != nil {
		return final.Snapshot{}, final.ErrFinalization
	}
	return wire.snapshot()
}

// CommitPodFinalization re-loads current bytes/CI/CAS under RC locks, performs
// the application's real crypto callback, then records typed qualification,
// terminal state, journal/projection and immutable receipt in one COMMIT. Lost
// acknowledgement returns zero even if persisted; no retry or binding follows.
func (s *PodFinalizationStore) CommitPodFinalization(ctx context.Context, e final.Expected, b selection.Binding, verify func(context.Context, final.Snapshot) error) (final.Receipt, error) {
	if s == nil || s.base == nil || verify == nil {
		return final.Receipt{}, final.ErrFinalization
	}
	if _, err := s.base.Now(ctx); err != nil {
		return final.Receipt{}, final.ErrFinalization
	}
	tx, err := s.base.base.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return final.Receipt{}, final.ErrFinalization
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	var wire podFinalizationWire
	if selectionQuery(ctx, tx, "SELECT pipeline_api.load_pod_finalization($1::uuid,$2::uuid)", &wire, e.Pod.Work.AttemptID, e.SelectionID) != nil {
		return final.Receipt{}, final.ErrFinalization
	}
	snapshot, err := wire.snapshot()
	if err != nil || !s.base.certificates(snapshot.Live.Current.Context.DatabaseNow) || verify(ctx, snapshot) != nil {
		return final.Receipt{}, final.ErrFinalization
	}
	command, err := json.Marshal(struct {
		CommandID, SelectionID string
		Binding                selection.Binding
		Conditions             selection.Conditions
		PlanID, PlanDigest     string
		Context                intake.Context
	}{e.CommandID, e.SelectionID, b, e.Conditions, e.PlanID, e.PlanDigest, e.Context})
	if err != nil {
		return final.Receipt{}, final.ErrFinalization
	}
	var receipt final.Receipt
	if selectionQuery(ctx, tx, "SELECT pipeline_api.finalize_pod($1::uuid,$2::jsonb)", &receipt, e.Pod.Work.AttemptID, string(command)) != nil {
		return final.Receipt{}, final.ErrFinalization
	}
	var clock struct {
		StoreID     string
		DatabaseNow time.Time
	}
	if selectionQuery(ctx, tx, "SELECT pipeline_api.pod_clock()", &clock) != nil || clock.StoreID != s.base.storeID || !s.base.certificates(clock.DatabaseNow) || !clock.DatabaseNow.Before(b.ValidUntil) || clock.DatabaseNow.Before(receipt.FinalizedAt) || receipt.CommandID != e.CommandID || receipt.SelectionID != e.SelectionID || receipt.VerificationID != b.VerificationID || receipt.State != final.State || receipt.Version != e.Conditions.AttemptVersion+1 || receipt.OperationVersion < e.Conditions.OperationVersion || receipt.FinalizedAt.Before(snapshot.Live.Current.Context.DatabaseNow) {
		return final.Receipt{}, final.ErrFinalization
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return final.Receipt{}, final.ErrFinalization
	}
	after, err := s.base.Now(ctx)
	if err != nil || after.Before(clock.DatabaseNow) {
		return final.Receipt{}, final.ErrFinalization
	}
	receipt.FinalizedAt = receipt.FinalizedAt.UTC()
	return receipt, nil
}

// ReadPodFinalization returns immutable scoped historical metadata by command
// ID, including after proof/head/key expiry or revocation. It authenticates no
// signature and grants no current retry/ownership/KMS capability.
func (s *PodFinalizationStore) ReadPodFinalization(ctx context.Context, id string) (final.Completion, error) {
	var completion final.Completion
	if s == nil || s.base == nil || s.base.queryPod(ctx, "SELECT pipeline_api.read_pod_finalization($1::uuid)", &completion, id) != nil {
		return final.Completion{}, final.ErrFinalization
	}
	completion.FinalizedAt = completion.FinalizedAt.UTC()
	completion.Binding.ValidUntil = completion.Binding.ValidUntil.UTC()
	return completion, nil
}
