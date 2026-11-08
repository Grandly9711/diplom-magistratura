package floorstore

import (
	"context"
	"time"

	"github.com/jackc/pgx/v5"
	recovery "pipeline-tool/internal/aprime/application/floorrecovery"
)

// Operator owns a separate one-shot restore connection, never normal consumer
// ports. SQL requires an owner-enrolled actual LOGIN/OID/service and exact permit;
// neither a writer nor local cache recovery credential receives this capability.
type Operator struct{ conn *pgx.Conn }

// ConnectOperator opens only explicit pinned mTLS using the same hardened parser
// as the floor reader. Caller supplies deadline and closes it; there is no DSN,
// environment, fallback, table write or automatic enrollment/permit API.
func ConnectOperator(ctx context.Context, o Options) (*Operator, error) {
	if o.Recovery {
		return nil, recovery.ErrRecovery
	}
	cfg, err := configuration(o)
	if err != nil {
		return nil, recovery.ErrRecovery
	}
	conn, err := pgx.ConnectConfig(ctx, cfg)
	if err != nil {
		return nil, recovery.ErrRecovery
	}
	return &Operator{conn: conn}, nil
}

// Install applies exact prepared public bytes in a primary READ COMMITTED
// transaction. Lost COMMIT gives zero even if committed; only explicit Confirm
// may reconcile it. No retry or rollback/reset of a committed cutover is issued.
func (o *Operator) Install(ctx context.Context, b []byte) (recovery.Receipt, error) {
	return o.queryRecovery(ctx, "SELECT * FROM floor_admin.reincarnate($1::bytea)", b)
}

// Confirm reads a matching current immutable cutover, with no installation or
// fallback. It also requires confirmed COMMIT before returning the receipt.
func (o *Operator) Confirm(ctx context.Context, b []byte) (recovery.Receipt, error) {
	return o.queryRecovery(ctx, "SELECT * FROM floor_admin.confirm($1::bytea)", b)
}
func (o *Operator) queryRecovery(ctx context.Context, q string, b []byte) (recovery.Receipt, error) {
	if o == nil || o.conn == nil || len(b) == 0 || len(b) > 2<<20 {
		return recovery.Receipt{}, recovery.ErrRecovery
	}
	tx, err := o.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return recovery.Receipt{}, recovery.ErrRecovery
	}
	defer func() {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(c)
	}()
	var r recovery.Receipt
	if tx.QueryRow(ctx, q, b).Scan(&r.ServiceID, &r.PreviousIncarnationID, &r.IncarnationID, &r.PlanDigest, &r.EnrollmentCount) != nil || ctx.Err() != nil {
		return recovery.Receipt{}, recovery.ErrRecovery
	}
	if tx.Commit(ctx) != nil {
		return recovery.Receipt{}, recovery.ErrRecovery
	}
	return r, nil
}

// Close releases the separate operator connection without retrying uncertain SQL.
func (o *Operator) Close(ctx context.Context) error {
	if o == nil || o.conn == nil {
		return nil
	}
	return o.conn.Close(ctx)
}
