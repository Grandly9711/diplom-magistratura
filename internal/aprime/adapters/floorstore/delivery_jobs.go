package floorstore

import (
	"context"
	"encoding/json"
	"time"

	"github.com/jackc/pgx/v5"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
)

// DeliveryJobs owns one scoped administrative connection to floor migration
// 003. It exposes no checkpoint mutation, recovery or publication authority.
type DeliveryJobs struct{ *deliveryConnection }

// deliveryConnection couples one PostgreSQL connection to an enrolled delivery scope. Its
// queue operations use that binding when selecting, claiming or completing a job so the
// worker cannot substitute another stream through a job identifier alone.
type deliveryConnection struct {
	conn  *pgx.Conn
	scope job.Scope
}

// ConnectDeliveryJobs opens the explicit floor worker mTLS connection. The
// SQL gateways authenticate the same scoped LOGIN/OID on each operation.
func ConnectDeliveryJobs(ctx context.Context, options Options, scope job.Scope) (*DeliveryJobs, error) {
	conn, err := connectDelivery(ctx, options, scope)
	if err != nil {
		return nil, err
	}
	return &DeliveryJobs{conn}, nil
}

func connectDelivery(ctx context.Context, options Options, scope job.Scope) (*deliveryConnection, error) {
	if options.Recovery || !scope.Valid() || ctx.Err() != nil {
		return nil, job.ErrJob
	}
	cfg, err := configuration(options)
	if err != nil {
		return nil, job.ErrJob
	}
	conn, err := pgx.ConnectConfig(ctx, cfg)
	if err != nil {
		return nil, job.ErrJob
	}
	return &deliveryConnection{conn: conn, scope: scope}, nil
}

// Read returns one administrative job after confirmed COMMIT. Revision zero
// selects the latest enrolled job. Missing or inconsistent metadata refuses.
func (s *DeliveryJobs) Read(ctx context.Context, revision int64) (job.Status, error) {
	result, err := s.read(ctx, revision)
	if err != nil || result == nil {
		return job.Status{}, job.ErrJob
	}
	return *result, nil
}

// ReadLatest distinguishes a confirmed empty queue from a failed or uncertain
// read. A failed read ends automatic polling.
func (s *DeliveryJobs) ReadLatest(ctx context.Context) (job.Status, bool, error) {
	result, err := s.read(ctx, 0)
	if result == nil {
		return job.Status{}, false, err
	}
	return *result, true, nil
}

func (s *DeliveryJobs) read(ctx context.Context, revision int64) (*job.Status, error) {
	if s == nil {
		return nil, job.ErrJob
	}
	var result *job.Status
	const statement = "SELECT coalesce(floor_api.read_delivery_job($1::uuid,$2::uuid,$3::uuid,$4::uuid,$5::text,$6::uuid,$7::bigint),'null'::jsonb)"
	if s.queryDelivery(ctx, statement, &result, revision) != nil {
		return nil, job.ErrJob
	}
	if result != nil && (!result.Valid() || result.Scope != s.scope || revision != 0 && result.Pin.Revision != revision) {
		return nil, job.ErrJob
	}
	return result, nil
}

// Claim confirms the selected revision's single claim before disclosing its
// token. Lost COMMIT gives zero and never opens a transfer.
func (s *DeliveryJobs) Claim(ctx context.Context, revision int64) (job.Claim, error) {
	if s == nil {
		return job.Claim{}, job.ErrJob
	}
	var result job.Claim
	const statement = "SELECT floor_api.claim_delivery_job($1::uuid,$2::uuid,$3::uuid,$4::uuid,$5::text,$6::uuid,$7::bigint)"
	if s.queryDelivery(ctx, statement, &result, revision) != nil {
		return job.Claim{}, job.ErrJob
	}
	return result, nil
}

// Report confirms one token-bound administrative result. An uncertain reply
// gives zero even if the report can later be read through status.
func (s *DeliveryJobs) Report(ctx context.Context, revision int64, token string, completion job.Result) (job.Status, error) {
	if s == nil {
		return job.Status{}, job.ErrJob
	}
	var result job.Status
	const statement = "SELECT floor_api.report_delivery_job($1::uuid,$2::uuid,$3::uuid,$4::uuid,$5::text,$6::uuid,$7::bigint,$8::uuid,$9::bigint,$10::text)"
	if s.queryDelivery(ctx, statement, &result, revision, token, completion.Sequence, completion.Digest) != nil {
		return job.Status{}, job.ErrJob
	}
	return result, nil
}

func (s *deliveryConnection) queryDelivery(ctx context.Context, statement string, dst any, revision int64, tail ...any) error {
	if s == nil || s.conn == nil || ctx.Err() != nil {
		return job.ErrJob
	}
	p := s.scope
	args := append([]any{p.ServiceID, p.IncarnationID, p.CheckpointID, p.EnrollmentID, p.Purpose, p.SnapshotID, revision}, tail...)
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return job.ErrJob
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	var raw []byte
	if tx.QueryRow(ctx, statement, args...).Scan(&raw) != nil || len(raw) == 0 || len(raw) > 8192 ||
		json.Unmarshal(raw, dst) != nil || ctx.Err() != nil {
		return job.ErrJob
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return job.ErrJob
	}
	return nil
}

// Close releases only this invocation's administrative connection.
func (s *DeliveryJobs) Close(ctx context.Context) error {
	if s == nil {
		return nil
	}
	return s.deliveryConnection.close(ctx)
}

func (s *deliveryConnection) close(ctx context.Context) error {
	if s == nil || s.conn == nil {
		return nil
	}
	return s.conn.Close(ctx)
}
