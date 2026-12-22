package finalizationreader

import (
	"context"
	"database/sql"
	"database/sql/driver"
	"errors"
	"fmt"
	"io"
	"reflect"
	"sync/atomic"
	"testing"

	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// Scripted driver tests failure boundaries, not PostgreSQL or authorization.
// Live driver/LOGIN checks are in the separate finalizationpg module.
type script struct {
	data                                            []byte
	rowCount                                        int
	columns                                         int
	beginErr, queryErr, rowErr, closeErr, commitErr error
	afterCommit                                     func()
	begins, queries, commits, rollbacks             atomic.Int64
	opts                                            driver.TxOptions
	args                                            []driver.NamedValue
}

// connector binds database/sql to the finalization reader's scripted driver and shares
// its state across transactions so the suite can inspect each requested operation.
type connector struct{ s *script }

func (c connector) Connect(context.Context) (driver.Conn, error) { return &conn{c.s}, nil }
func (c connector) Driver() driver.Driver                        { return fakeDriver{c.s} }

// fakeDriver implements the test driver interface for finalization reads. The configured
// connector controls how connections obtain the scripted state.
type fakeDriver struct{ s *script }

func (d fakeDriver) Open(string) (driver.Conn, error) { return &conn{d.s}, nil }

// conn records the transaction and query used by the finalization reader. Its scripted
// behavior lets cases exercise errors or malformed responses at the database boundary.
type conn struct{ s *script }

func (c *conn) Prepare(string) (driver.Stmt, error) { return nil, errors.New("unexpected prepare") }
func (c *conn) Close() error                        { return nil }
func (c *conn) Begin() (driver.Tx, error)           { return nil, errors.New("BeginTx required") }
func (c *conn) BeginTx(_ context.Context, o driver.TxOptions) (driver.Tx, error) {
	c.s.begins.Add(1)
	c.s.opts = o
	if c.s.beginErr != nil {
		return nil, c.s.beginErr
	}
	return &transaction{c.s}, nil
}
func (c *conn) QueryContext(_ context.Context, q string, args []driver.NamedValue) (driver.Rows, error) {
	c.s.queries.Add(1)
	c.s.args = append([]driver.NamedValue(nil), args...)
	if q != loadSQL {
		return nil, errors.New("wrong fixed statement")
	}
	if c.s.queryErr != nil {
		return nil, c.s.queryErr
	}
	return &rows{s: c.s}, nil
}

// transaction records commit and rollback on the scripted finalization read. The suite
// can observe whether the adapter exposed a snapshot after an unconfirmed transaction.
type transaction struct{ s *script }

func (t *transaction) Commit() error {
	t.s.commits.Add(1)
	if t.s.afterCommit != nil {
		t.s.afterCommit()
	}
	return t.s.commitErr
}
func (t *transaction) Rollback() error { t.s.rollbacks.Add(1); return nil }

// rows serves the scripted result of the finalization query and tracks the current row.
// The reader must handle the supplied row and its completion before it can report
// success.
type rows struct {
	s        *script
	position int
}

func (r *rows) Columns() []string {
	if r.s.columns == 2 {
		return []string{"document", "unexpected"}
	}
	return []string{"document"}
}
func (r *rows) Close() error { return r.s.closeErr }
func (r *rows) Next(values []driver.Value) error {
	if r.position >= r.s.rowCount {
		if r.s.rowErr != nil {
			return r.s.rowErr
		}
		return io.EOF
	}
	r.position++
	values[0] = r.s.data
	if len(values) > 1 {
		values[1] = "extra"
	}
	return nil
}

func fixture(t *testing.T) (app.WitnessFinalizationSnapshot, string) {
	t.Helper()
	uuid := func(n int) string { return fmt.Sprintf("00000000-0000-4000-8000-%012d", n) }
	id := effect.Identity{OperationID: uuid(1), EffectID: uuid(2), PlanID: uuid(3)}
	targetSpec, err := target.New(target.Fields{ClusterIdentity: "fixture/cluster", Namespace: "apps", APIVersion: "apps/v1", Kind: "Deployment", Name: "service", Container: "app"})
	if err != nil {
		t.Fatal(err)
	}
	m := plan.Metadata{Identity: id, Target: targetSpec, IntentRef: "intent", IntentRevision: 42, PrincipalRef: "principal", ClientRequestID: "request", Transport: plan.DirectMTLS, OwnerRef: "owner", ArtifactAuthorizationRef: "authorization", DesiredStateRef: "desired"}
	p, err := plan.NewCreate(m, plan.AbsenceSnapshot{Target: targetSpec, ObservationRef: "absence"})
	if err != nil {
		t.Fatal(err)
	}
	e, err := effect.New(id)
	if err != nil {
		t.Fatal(err)
	}
	key := app.AttemptKey{Store: app.StoreIdentity{UUID: uuid(90), SchemaVersion: 1, CanonicalizationVersion: 1}, Scope: app.Scope{ControlDomainID: uuid(91), PlacementID: uuid(4), CoordinationID: uuid(5)}, WorkerID: "worker", Epoch: 7, Identity: id}
	s := app.WitnessFinalizationSnapshot{Work: app.AttemptSnapshot{Key: key, Placement: app.Placement{ClusterIdentity: "fixture/cluster", Namespace: "apps", Deployment: "service"}, Operation: app.OperationSnapshot{ID: id.OperationID, Version: 10, State: app.OperationActive, Intent: app.AcceptedIntent{Target: targetSpec, IntentRef: m.IntentRef, IntentRevision: m.IntentRevision, PrincipalRef: m.PrincipalRef, ClientRequestID: m.ClientRequestID, Transport: m.Transport, OwnerRef: m.OwnerRef, ArtifactAuthorizationRef: m.ArtifactAuthorizationRef, DesiredStateRef: m.DesiredStateRef}}, Plan: p, Effect: e}, Gate: app.GateSnapshot{Key: app.GateKey{Store: key.Store, Cluster: app.PhysicalClusterID(uuid(92))}, Generation: app.GateGeneration{Version: 1, AdmissionEpoch: 1}, Stage: app.GateOpen, ProfileRef: "profile"}, Journal: []effect.JournalEntry{}}
	return s, uuid(99)
}

func TestReadTransactionAndDetachedMetadata(t *testing.T) {
	want, id := fixture(t)
	data, err := finalizationcodec.Encode(want)
	if err != nil {
		t.Fatal(err)
	}
	s := &script{data: data, rowCount: 1}
	db := sql.OpenDB(connector{s})
	defer db.Close()
	r, err := New(db, want.Work.Key.Store)
	if err != nil {
		t.Fatal(err)
	}
	for range 2 {
		got, err := r.LoadWitnessFinalization(context.Background(), want.Work.Key, want.Gate.Key, id)
		if err != nil || !reflect.DeepEqual(got, want) {
			t.Fatalf("lost metadata: %v", err)
		}
		got.Work.Operation.ID = "caller-edit"
	}
	if s.begins.Load() != 2 || s.queries.Load() != 2 || s.commits.Load() != 2 || !s.opts.ReadOnly || s.opts.Isolation != driver.IsolationLevel(sql.LevelReadCommitted) {
		t.Fatal("fresh explicit read-only transaction required for every Load")
	}
	if len(s.args) != 13 || s.args[0].Value != want.Work.Key.Store.UUID || s.args[7].Value != want.Work.Key.WorkerID || s.args[8].Value != want.Work.Key.Epoch || s.args[12].Value != id {
		t.Fatal("exact parameters lost")
	}
}

func TestReadErrorsReturnZeroWithoutRetry(t *testing.T) {
	for _, name := range []string{"begin", "query", "query_bad_connection", "no_rows", "extra_rows", "columns", "late_row_error", "close", "decode", "context_metadata", "commit", "commit_bad_connection", "cancel_after_commit"} {
		t.Run(name, func(t *testing.T) {
			want, id := fixture(t)
			data, err := finalizationcodec.Encode(want)
			if err != nil {
				t.Fatal(err)
			}
			s := &script{data: data, rowCount: 1}
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			switch name {
			case "begin":
				s.beginErr = errors.New("begin unavailable")
			case "query":
				s.queryErr = errors.New("query interrupted")
			case "query_bad_connection":
				s.queryErr = driver.ErrBadConn
			case "no_rows":
				s.rowCount = 0
			case "extra_rows":
				s.rowCount = 2
			case "columns":
				s.columns = 2
			case "late_row_error":
				s.rowErr = errors.New("stream failed after document row")
			case "close":
				s.closeErr = errors.New("row completion lost")
			case "decode":
				s.data = []byte(`null`)
			case "context_metadata":
				wrong := want
				wrong.Work.Operation.Intent.IntentRef = "foreign-intent"
				s.data, err = finalizationcodec.Encode(wrong)
				if err != nil {
					t.Fatal(err)
				}
			case "commit":
				s.commitErr = errors.New("read commit response lost")
			case "commit_bad_connection":
				s.commitErr = driver.ErrBadConn
			case "cancel_after_commit":
				s.afterCommit = cancel
			}
			db := sql.OpenDB(connector{s})
			defer db.Close()
			r, err := New(db, want.Work.Key.Store)
			if err != nil {
				t.Fatal(err)
			}
			got, err := r.LoadWitnessFinalization(ctx, want.Work.Key, want.Gate.Key, id)
			if err == nil || !reflect.DeepEqual(got, app.WitnessFinalizationSnapshot{}) {
				t.Fatal("read error returned usable metadata")
			}
			if s.begins.Load() != 1 || s.queries.Load() > 1 {
				t.Fatal("read error triggered retry")
			}
			if (name == "commit" || name == "commit_bad_connection") && s.commits.Load() != 1 {
				t.Fatal("commit fault not exercised")
			}
		})
	}
}

func TestInvalidPinsAndCancelledContextDoNoIO(t *testing.T) {
	want, id := fixture(t)
	s := &script{}
	db := sql.OpenDB(connector{s})
	defer db.Close()
	if _, err := New(nil, want.Work.Key.Store); !errors.Is(err, app.ErrConfiguration) {
		t.Fatal("nil pool accepted")
	}
	bad := want.Work.Key.Store
	bad.UUID = "opaque"
	if _, err := New(db, bad); !errors.Is(err, app.ErrConfiguration) {
		t.Fatal("non-UUID SQL pin accepted")
	}
	r, err := New(db, want.Work.Key.Store)
	if err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{"store", "gate", "uuid", "worker", "id", "cancelled"} {
		t.Run(name, func(t *testing.T) {
			key, gate, attemptID := want.Work.Key, want.Gate.Key, id
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			switch name {
			case "store":
				key.Store.SchemaVersion++
			case "gate":
				gate.Store.CanonicalizationVersion++
			case "uuid":
				key.Identity.EffectID = "00000000-0000-4000-8000-00000000000A"
			case "worker":
				key.WorkerID = " worker"
			case "id":
				attemptID = "opaque-attempt"
			case "cancelled":
				cancel()
			}
			got, err := r.LoadWitnessFinalization(ctx, key, gate, attemptID)
			if err == nil || !reflect.DeepEqual(got, app.WitnessFinalizationSnapshot{}) {
				t.Fatal("invalid request returned metadata")
			}
		})
	}
	if s.begins.Load() != 0 || s.queries.Load() != 0 {
		t.Fatal("invalid local request performed I/O")
	}
}
