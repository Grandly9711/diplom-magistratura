package observationstore

import (
	"context"
	"encoding/json"
	"time"

	"github.com/jackc/pgx/v5"
	job "pipeline-tool/internal/aprime/application/truststatejob"
)

// PodPublicationJobs is the scoped 030 claim/report connection. Callers serialize
// its use. Each write returns a result after its own confirmed COMMIT.
type PodPublicationJobs struct{ Store *Store }

// Read projects administrative state for an exact revision or the latest
// enrolled job at revision zero. Absent or invalid metadata returns an error.
func (s PodPublicationJobs) Read(ctx context.Context, snapshotID string, revision int64) (job.Status, error) {
	var status job.Status
	const query = "SELECT pipeline_api.read_pod_trust_state_job($1::uuid, $2::bigint)"
	if s.Store.queryBounded(ctx, query, &status, 8192, snapshotID, revision) != nil || ctx.Err() != nil ||
		!status.Valid() || status.Event.SnapshotID != snapshotID || revision != 0 && status.Event.Revision != revision {
		return job.Status{}, ErrStore
	}
	return status, nil
}

// Claim persists the selected current job's only claim. An uncertain COMMIT
// returns zero even if inspection later shows a durable claim.
func (s PodPublicationJobs) Claim(ctx context.Context, snapshotID string, revision int64) (job.Claim, error) {
	var claim job.Claim
	const query = "SELECT pipeline_api.claim_pod_trust_state_job($1::uuid, $2::bigint)"
	if err := s.Store.confirmedJobQuery(ctx, query, &claim, snapshotID, revision); err != nil {
		return job.Claim{}, err
	}
	return claim, nil
}

// Report correlates one claimed worker's completion with its accepted envelope.
// An empty digest records attention required. The caller inspects uncertain
// completion without sending another report.
func (s PodPublicationJobs) Report(ctx context.Context, snapshotID string, revision int64, token, digest string) (job.Status, error) {
	var status job.Status
	const query = "SELECT pipeline_api.report_pod_trust_state_job($1::uuid, $2::bigint, $3::uuid, $4::text)"
	if err := s.Store.confirmedJobQuery(ctx, query, &status, snapshotID, revision, token, digest); err != nil {
		return job.Status{}, err
	}
	return status, nil
}

func (s *Store) confirmedJobQuery(ctx context.Context, query string, result any, args ...any) error {
	if s == nil || s.conn == nil || ctx.Err() != nil {
		return ErrStore
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return ErrStore
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	var raw []byte
	if tx.QueryRow(ctx, query, args...).Scan(&raw) != nil || len(raw) > 8192 ||
		json.Unmarshal(raw, result) != nil || ctx.Err() != nil {
		return ErrStore
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return ErrStore
	}
	return nil
}
