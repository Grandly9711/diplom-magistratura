package uncertaintywriter

import (
	"context"
	"database/sql"
	"database/sql/driver"
	"errors"
	"fmt"
	"math"
	"reflect"
	"strings"
	"sync"
	"testing"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
)

// scriptDriver isolates transaction failure boundaries. It supplies no SQL
// authorization or persisted-record evidence; the separate live suite does.
type script struct {
	sync.Mutex
	begins, writes, commits, rollbacks int
	opts                               driver.TxOptions
	calls                              []string
	args                               []driver.NamedValue
	failAt                             int
	failure                            error
	beginError, commitError            error
	rowError                           error
	rows                               int64
	afterWrite, afterCommit            func()
}

// scriptConnector supplies the scripted database connection for a uncertainty transition
// write. Sharing the script lets the test inspect the sequence and parameters of
// operations.
type scriptConnector struct{ s *script }

// scriptDriver satisfies the database driver interface while refusing unconfigured Open
// calls. The test connects through the explicitly supplied scriptConnector.
type scriptDriver struct{}

// scriptConn checks the transaction and execution requests made by the uncertainty
// transition writer and returns the outcomes selected by the test. Unsupported operations
// fail to expose unexpected database access.
type scriptConn struct{ s *script }

// scriptTx supplies the scripted commit and rollback outcomes. This gives the test a
// controllable boundary between a successful write call and a confirmed uncertainty
// transition transaction.
type scriptTx struct{ s *script }

// scriptResult supplies the affected-row result for the uncertainty transition write. The
// writer must handle its reported count or error before treating the operation as
// successful.
type scriptResult struct{ s *script }

func (scriptDriver) Open(string) (driver.Conn, error) { return nil, errors.New("connector only") }
func (c scriptConnector) Driver() driver.Driver       { return scriptDriver{} }
func (c scriptConnector) Connect(context.Context) (driver.Conn, error) {
	return &scriptConn{c.s}, nil
}
func (*scriptConn) Prepare(string) (driver.Stmt, error) { return nil, errors.New("unexpected prepare") }
func (*scriptConn) Close() error                        { return nil }
func (*scriptConn) Begin() (driver.Tx, error)           { return nil, errors.New("unexpected Begin") }
func (c *scriptConn) BeginTx(_ context.Context, o driver.TxOptions) (driver.Tx, error) {
	c.s.Lock()
	defer c.s.Unlock()
	c.s.begins++
	c.s.opts = o
	if c.s.beginError != nil {
		return nil, c.s.beginError
	}
	return scriptTx{c.s}, nil
}
func (c *scriptConn) ExecContext(_ context.Context, q string, args []driver.NamedValue) (driver.Result, error) {
	c.s.Lock()
	defer c.s.Unlock()
	c.s.calls = append(c.s.calls, q)
	if strings.Contains(q, "write_api.record_dispatch_uncertainty(") {
		c.s.writes++
		c.s.args = append([]driver.NamedValue(nil), args...)
		if c.s.afterWrite != nil {
			c.s.afterWrite()
		}
	}
	if len(c.s.calls) == c.s.failAt {
		return nil, c.s.failure
	}
	return scriptResult{c.s}, nil
}
func (t scriptTx) Commit() error {
	t.s.Lock()
	defer t.s.Unlock()
	t.s.commits++
	if t.s.afterCommit != nil {
		t.s.afterCommit()
	}
	return t.s.commitError
}
func (t scriptTx) Rollback() error {
	t.s.Lock()
	defer t.s.Unlock()
	t.s.rollbacks++
	return nil
}
func (scriptResult) LastInsertId() (int64, error) { return 0, errors.New("not supported") }
func (r scriptResult) RowsAffected() (int64, error) {
	return r.s.rows, r.s.rowError
}

func uuid(n int) string { return fmt.Sprintf("00000000-0000-4000-8000-%012d", n) }
func request() (app.GateKey, Command) {
	s := app.StoreIdentity{UUID: uuid(90), SchemaVersion: 1, CanonicalizationVersion: 2}
	return app.GateKey{Store: s, Cluster: app.PhysicalClusterID(uuid(92))}, Command{
		Key: app.AttemptKey{Store: s, Scope: app.Scope{ControlDomainID: uuid(91), PlacementID: uuid(104), CoordinationID: uuid(105)},
			Identity: effect.Identity{OperationID: uuid(101), EffectID: uuid(102), PlanID: uuid(103)}, WorkerID: "worker-1", Epoch: 7},
		Gate: app.GateKey{Store: s, Cluster: app.PhysicalClusterID(uuid(92))}, ExpectedOperationVersion: math.MaxInt64, ExpectedEffectVersion: 3, ExpectedAttemptVersion: 2, AttemptID: uuid(113)}
}
func setup(t *testing.T, s *script) *Writer {
	t.Helper()
	db := sql.OpenDB(scriptConnector{s})
	t.Cleanup(func() { db.Close() })
	g, _ := request()
	w, err := New(db, g.Store)
	if err != nil {
		t.Fatal(err)
	}
	return w
}

func TestProfileAndExactRequest(t *testing.T) {
	s := &script{rows: 1}
	w := setup(t, s)
	_, in := request()
	if err := w.RecordDispatchUncertainty(context.Background(), in); err != nil {
		t.Fatal(err)
	}
	want := []any{uuid(90), int64(1), int64(2), uuid(91), uuid(104), uuid(105), uuid(92), "worker-1", int64(7), uuid(101), uuid(102), uuid(103), int64(math.MaxInt64), int64(3), uuid(113), int64(2)}
	var got []any
	for i, a := range s.args {
		if a.Ordinal != i+1 || a.Name != "" {
			t.Fatal("named or reordered binding")
		}
		got = append(got, a.Value)
	}
	if !reflect.DeepEqual(got, want) || s.opts.ReadOnly || s.opts.Isolation != driver.IsolationLevel(sql.LevelReadCommitted) ||
		s.begins != 1 || s.writes != 1 || s.commits != 1 || s.rollbacks != 0 {
		t.Fatalf("unexpected transaction/bindings: %+v args=%v", s, got)
	}
	if len(s.calls) != 5 || s.calls[0] != "SET TRANSACTION READ WRITE" || s.calls[1] != "SET LOCAL synchronous_commit=on" ||
		s.calls[2] != "SET LOCAL lock_timeout='4s'" || s.calls[3] != "SET LOCAL idle_in_transaction_session_timeout='10s'" {
		t.Fatal("profile not fixed before the single write")
	}
}

func TestRejectsLocallyWithoutIO(t *testing.T) {
	for _, name := range []string{"store", "gate_store", "uuid", "worker", "epoch", "operation_version", "retry", "attempt_version", "cancelled"} {
		t.Run(name, func(t *testing.T) {
			s := &script{rows: 1}
			w := setup(t, s)
			_, in := request()
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			want := app.ErrRequest
			switch name {
			case "store":
				in.Key.Store.SchemaVersion++
				want = app.ErrStoreIdentity
			case "gate_store":
				in.Gate.Store.UUID = uuid(89)
				want = app.ErrStoreIdentity
			case "uuid":
				in.AttemptID = "ABCDEF00-0000-4000-8000-000000000113"
			case "worker":
				in.Key.WorkerID = " worker-1"
			case "epoch":
				in.Key.Epoch = 0
			case "operation_version":
				in.ExpectedOperationVersion = -1
			case "retry":
				in.ExpectedEffectVersion = 1
			case "attempt_version":
				in.ExpectedAttemptVersion = 1
			case "cancelled":
				cancel()
				want = context.Canceled
			}
			if err := w.RecordDispatchUncertainty(ctx, in); !errors.Is(err, want) || s.begins != 0 {
				t.Fatalf("error=%v, begins=%d", err, s.begins)
			}
		})
	}
}

func TestFailuresNeverRetryOrConfirm(t *testing.T) {
	boom := errors.New("injected failure")
	for _, name := range []string{"begin", "profile_rw", "profile_sync", "profile_lock", "profile_idle", "write", "bad_connection_write", "tag_error", "tag_count", "commit", "bad_connection_commit", "cancel_before_commit", "cancel_after_commit"} {
		t.Run(name, func(t *testing.T) {
			s := &script{rows: 1, failure: boom}
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			wantCommits, wantWrites, unconfirmed := 0, 1, false
			cause := boom
			switch name {
			case "begin":
				s.beginError, wantWrites = boom, 0
			case "profile_rw", "profile_sync", "profile_lock", "profile_idle":
				s.failAt, wantWrites = map[string]int{"profile_rw": 1, "profile_sync": 2, "profile_lock": 3, "profile_idle": 4}[name], 0
			case "write":
				s.failAt = 5
			case "bad_connection_write":
				s.failAt, s.failure, cause = 5, driver.ErrBadConn, driver.ErrBadConn
			case "tag_error":
				s.rowError = boom
			case "tag_count":
				s.rows, cause = 2, nil
			case "commit":
				s.commitError, wantCommits, unconfirmed = boom, 1, true
			case "bad_connection_commit":
				s.commitError, cause, wantCommits, unconfirmed = driver.ErrBadConn, driver.ErrBadConn, 1, true
			case "cancel_before_commit":
				s.afterWrite, cause = cancel, context.Canceled
			case "cancel_after_commit":
				s.afterCommit, cause, wantCommits, unconfirmed = cancel, context.Canceled, 1, true
			}
			w := setup(t, s)
			_, in := request()
			err := w.RecordDispatchUncertainty(ctx, in)
			if err == nil || (cause != nil && !errors.Is(err, cause)) || errors.Is(err, ErrUnconfirmed) != unconfirmed {
				t.Fatalf("unexpected error classification: %v", err)
			}
			s.Lock()
			defer s.Unlock()
			if s.begins != 1 || s.writes != wantWrites || s.commits != wantCommits {
				t.Fatalf("repeated/incorrect transaction: begins=%d writes=%d commits=%d", s.begins, s.writes, s.commits)
			}
			// Context cancellation may race the driver's asynchronous rollback.
			// Ordinary pre-COMMIT failures must synchronously release the Tx.
			if name != "cancel_before_commit" {
				wantRollbacks := 1
				if wantCommits != 0 || name == "begin" {
					wantRollbacks = 0
				}
				if s.rollbacks != wantRollbacks {
					t.Fatalf("transaction not released: rollbacks=%d want=%d", s.rollbacks, wantRollbacks)
				}
			}
		})
	}
}

func TestInvalidConfiguration(t *testing.T) {
	g, in := request()
	if w, err := New(nil, g.Store); w != nil || !errors.Is(err, app.ErrConfiguration) {
		t.Fatal("nil pool accepted")
	}
	s := &script{rows: 1}
	db := sql.OpenDB(scriptConnector{s})
	defer db.Close()
	for _, store := range []app.StoreIdentity{{}, {UUID: g.Store.UUID, SchemaVersion: math.MaxInt32 + 1, CanonicalizationVersion: 2}} {
		if w, err := New(db, store); w != nil || !errors.Is(err, app.ErrConfiguration) {
			t.Fatal("invalid store accepted")
		}
	}
	var w *Writer
	if err := w.RecordDispatchUncertainty(context.Background(), in); !errors.Is(err, app.ErrConfiguration) {
		t.Fatal("nil writer accepted")
	}
}
