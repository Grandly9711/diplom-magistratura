package dispatchfencestore

import (
	"context"
	"regexp"
	"sync"

	"github.com/jackc/pgx/v5"
	"pipeline-tool/internal/aprime/application/executor"
)

var anchorInstance = regexp.MustCompile(`^[0-9]{1,20}:[0-9]{1,10}$`)

var _ executor.DispatchRecoveryGate = (*Store)(nil)

// heldFence owns the connection and transaction holding the scoped incarnation lock
// across one dispatch. Its mutex protects use and release. Burn rechecks the held session
// around durable state changes before the caller may send the request.
type heldFence struct {
	store *Store
	conn  *pgx.Conn
	tx    pgx.Tx
	mu    sync.Mutex
	used  bool
}

// Hold acquires a shared registry lock for this scoped incarnation. The caller
// releases it after its one transport call, including error or cancellation.
func (s *Store) Hold(ctx context.Context) (executor.DispatchFence, func(), error) {
	if s == nil || s.continuity == nil {
		return nil, nil, executor.ErrDispatchRecovery
	}
	conn, err := pgx.ConnectConfig(ctx, s.continuity.Copy())
	if err != nil {
		return nil, nil, executor.ErrDispatchRecovery
	}
	tx, err := conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted, AccessMode: pgx.ReadWrite})
	if err != nil {
		closeConnection(conn)
		return nil, nil, executor.ErrDispatchRecovery
	}
	hold := &heldFence{store: s, conn: conn, tx: tx}
	if err := hold.requireActive(ctx); err != nil {
		hold.release()
		return nil, nil, err
	}
	return hold, hold.release, nil
}

func (h *heldFence) requireActive(ctx context.Context) error {
	s := h.store
	var active bool
	err := h.tx.QueryRow(ctx, `SELECT dispatch_continuity_api.require_active($1::uuid,$2::uuid,$3::text,$4::uuid,$5::uuid,$6::text)`,
		s.anchorID, s.incarnation, s.instance, s.pin.AuthorityID, s.pin.LineageID, s.pin.ScopeID).Scan(&active)
	if err != nil || !active || ctx.Err() != nil {
		return executor.ErrDispatchRecovery
	}
	return nil
}

// Burn uses the already locked gate. It reconfirms the session after both
// durable commits, before the transport can write the request.
func (h *heldFence) Burn(ctx context.Context, expected executor.Expected) error {
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.conn == nil || h.used || ctx.Err() != nil {
		return executor.ErrDispatchRecovery
	}
	h.used = true
	if err := h.store.burn(ctx, expected); err != nil {
		return err
	}
	// A query on this transaction confirms the original session still holds
	// the lock, including when an operator is waiting to freeze the head.
	var alive bool
	if err := h.tx.QueryRow(ctx, `SELECT TRUE`).Scan(&alive); err != nil || !alive || ctx.Err() != nil {
		return executor.ErrDispatchRecovery
	}
	return nil
}

func (h *heldFence) release() {
	h.mu.Lock()
	defer h.mu.Unlock()
	if h.conn != nil {
		closeConnection(h.conn)
		h.conn = nil
	}
}
