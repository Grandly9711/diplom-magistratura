// Package uncertainpg exercises the narrow uncertainty writer with actual PostgreSQL
// LOGINs and pgx. Only the runner/operator seeds records. Driver faults alter
// transaction completion, never SQL results, identity or authorization.
package uncertainpg

import (
	"bytes"
	"context"
	"database/sql"
	"database/sql/driver"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/stdlib"
	"pipeline-tool/internal/adapters/postgresql/attemptreader"
	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	"pipeline-tool/internal/adapters/postgresql/uncertaintywriter"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// descriptor locates one generated uncertain attempt update case by its attempt key, gate
// and attempt ID. The fixture supplies it independently of the SQL response being
// checked.
type descriptor struct {
	Name      string
	Key       app.AttemptKey
	Gate      app.GateKey
	AttemptID string
}

var injected = errors.New("driver injected completion failure")

// fault is armed once per writer pool. Counters prove no business-call replay;
// the connection remains a real pgx connection under its original LOGIN.
type fault struct {
	sync.Mutex
	mode                    string
	writes, begins, commits int
	profile                 []string
	cancel                  context.CancelFunc
	pid                     atomic.Uint32
}

// connector wraps the actual PostgreSQL connector for the uncertain attempt update
// experiment and propagates the selected fault behavior into each acquired connection.
type connector struct {
	driver.Connector
	f *fault
}

// conn forwards real transaction and statement operations while observing the uncertain
// attempt update path. The selected test fault can alter the result seen by the caller.
type conn struct {
	*stdlib.Conn
	f *fault
}

// transaction wraps the uncertain attempt update commit so the experiment can control its
// reported outcome. The harness reads persistent state independently to resolve what
// actually committed.
type transaction struct {
	driver.Tx
	c *conn
}

func (c connector) Connect(ctx context.Context) (driver.Conn, error) {
	x, err := c.Connector.Connect(ctx)
	if err != nil {
		return nil, err
	}
	pg := x.(*stdlib.Conn)
	c.f.pid.Store(pg.Conn().PgConn().PID())
	return &conn{Conn: pg, f: c.f}, nil
}
func (c *conn) BeginTx(ctx context.Context, opts driver.TxOptions) (driver.Tx, error) {
	c.f.Lock()
	c.f.begins++
	c.f.Unlock()
	tx, err := c.Conn.BeginTx(ctx, opts)
	if err != nil {
		return nil, err
	}
	return transaction{Tx: tx, c: c}, nil
}
func (c *conn) ExecContext(ctx context.Context, q string, args []driver.NamedValue) (driver.Result, error) {
	if strings.Contains(q, "write_api.record_dispatch_uncertainty(") {
		var syncMode, isolation, readOnly, lockTimeout, idleTimeout, user string
		err := c.Conn.Conn().QueryRow(ctx, "SELECT current_setting('synchronous_commit'),current_setting('transaction_isolation'),current_setting('transaction_read_only'),current_setting('lock_timeout'),current_setting('idle_in_transaction_session_timeout'),session_user").Scan(&syncMode, &isolation, &readOnly, &lockTimeout, &idleTimeout, &user)
		if err != nil {
			return nil, err
		}
		c.f.Lock()
		c.f.writes++
		c.f.profile = []string{syncMode, isolation, readOnly, lockTimeout, idleTimeout, user}
		c.f.Unlock()
	}
	return c.Conn.ExecContext(ctx, q, args)
}
func (t transaction) Commit() error {
	f := t.c.f
	f.Lock()
	mode, cancel := f.mode, f.cancel
	f.mode = ""
	f.commits++
	f.Unlock()
	if mode == "before" {
		if err := t.Tx.Rollback(); err != nil {
			return err
		}
		return injected
	}
	if mode == "profile_off" {
		if _, err := t.c.Conn.ExecContext(context.Background(), "SET LOCAL synchronous_commit=off", nil); err != nil {
			return err
		}
	}
	err := t.Tx.Commit()
	if err != nil {
		return err
	}
	if mode == "after" {
		return injected
	}
	if mode == "cancel_after" {
		cancel()
	}
	return nil
}

func open(database, user string, f *fault) (*sql.DB, error) {
	config, err := pgx.ParseConfig("host=/var/run/postgresql port=5432 sslmode=disable")
	if err != nil {
		return nil, err
	}
	config.Database, config.User, config.Password = database, user, ""
	config.RuntimeParams = map[string]string{"application_name": "aprime-uncertainty-writer"}
	var c driver.Connector = stdlib.GetConnector(*config)
	if f != nil {
		c = connector{Connector: c, f: f}
	}
	db := sql.OpenDB(c)
	db.SetMaxOpenConns(4)
	return db, nil
}
func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}
func state(err error) string {
	var s interface{ SQLState() string }
	if errors.As(err, &s) {
		return s.SQLState()
	}
	return ""
}

var cases = []string{"Create", "Update", "ForeignDomain", "Closed", "Cancelled", "Superseded", "Replay",
	"ForeignLOGIN", "NoWriteACL", "StaleCAS", "Expired", "ReplacedClaim", "NewClaim", "JournalFailure",
	"BeforeCommitError", "AfterCommitError", "CancelAfterCommit", "DeferredCommitError", "CancelDuringCall", "WrongParent", "Retired"}

func TestUncertaintyWriterPostgreSQL(t *testing.T) {
	if os.Getenv("APRIME_UNCERTAINTY_DISPOSABLE") != "true" || os.Getenv("APRIME_UNCERTAINTY_TOKEN") == "" {
		t.Fatal("runner-owned disposable marker required; no SKIP")
	}
	root, err := open("postgres", "postgres", nil)
	must(t, err)
	defer root.Close()
	var token string
	must(t, root.QueryRow("SELECT token FROM public.aprime_uncertainty_stand").Scan(&token))
	if token != os.Getenv("APRIME_UNCERTAINTY_TOKEN") {
		t.Fatal("disposable marker mismatch")
	}
	data, err := os.ReadFile("/tmp/uncertainty-fixtures/descriptors.json")
	must(t, err)
	var descriptors []descriptor
	must(t, json.Unmarshal(data, &descriptors))
	anchors := map[string]descriptor{}
	for _, d := range descriptors {
		anchors[d.Name] = d
	}
	for n, name := range cases {
		t.Run(name, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
			defer cancel()
			database := fmt.Sprintf("a_prime_test_uncertainty_go_%d", n)
			_, err := root.ExecContext(ctx, "CREATE DATABASE "+database+" TEMPLATE a_prime_test_uncertainty_go_template")
			must(t, err)
			admin, err := open(database, "postgres", nil)
			must(t, err)
			defer admin.Close()
			d, role, readRole := anchors["create"], "uncertain_main", "uncertain_read_main"
			if name == "Update" {
				d, role, readRole = anchors["update"], "uncertain_update", "uncertain_read_update"
			}
			if name == "ForeignDomain" {
				d, role, readRole = anchors["foreign"], "uncertain_foreign", "uncertain_read_foreign"
			}
			if name == "ForeignLOGIN" {
				role = "uncertain_foreign"
			}
			if name == "NoWriteACL" {
				role = "uncertain_no_write"
			}
			setup := map[string]string{
				"Closed":         "UPDATE read_core.gates SET stage='closed',version=version+1",
				"Cancelled":      "UPDATE read_core.operations SET state='cancelled',cancel_requested=true",
				"Superseded":     "UPDATE read_core.operations SET state='superseded',superseded=true",
				"Expired":        "UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()-interval '1 second'",
				"ReplacedClaim":  "UPDATE read_core.coordination_scopes SET epoch=epoch+1",
				"NewClaim":       "UPDATE read_core.coordination_scopes SET holder_worker_id='recovery-worker',epoch=epoch+1",
				"Retired":        "UPDATE read_core.physical_clusters SET state='retired'",
				"JournalFailure": `CREATE FUNCTION public.fail_uncertainty() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION USING ERRCODE='PDU99',MESSAGE='injected journal failure'; END $$; CREATE TRIGGER fail_uncertainty BEFORE INSERT ON read_core.journal FOR EACH ROW EXECUTE FUNCTION public.fail_uncertainty()`,
			}
			if statement := setup[name]; statement != "" {
				_, err = admin.ExecContext(ctx, statement)
				must(t, err)
			}
			if name == "NewClaim" {
				d.Key.WorkerID, d.Key.Epoch = "recovery-worker", 8
				role, readRole = "uncertain_recovery", "uncertain_read_recovery"
			}
			f := &fault{cancel: cancel}
			switch name {
			case "BeforeCommitError":
				f.mode = "before"
			case "AfterCommitError":
				f.mode = "after"
			case "CancelAfterCommit":
				f.mode = "cancel_after"
			case "DeferredCommitError":
				f.mode = "profile_off"
			}
			pool, err := open(database, role, f)
			must(t, err)
			pool.SetMaxOpenConns(1)
			defer pool.Close()
			rp, err := open(database, readRole, nil)
			must(t, err)
			defer rp.Close()
			r, err := attemptreader.New(rp, d.Key.Store)
			must(t, err)
			q, err := app.NewAttemptQueryService(r, d.Key.Store)
			must(t, err)
			w, err := uncertaintywriter.New(pool, d.Key.Store)
			must(t, err)
			in := uncertaintywriter.Command{Key: d.Key, Gate: d.Gate, AttemptID: d.AttemptID,
				ExpectedOperationVersion: 10, ExpectedEffectVersion: 3, ExpectedAttemptVersion: 2}
			if name == "StaleCAS" {
				in.ExpectedOperationVersion++
			}
			if name == "WrongParent" {
				in.Gate = anchors["isolated"].Gate
			}
			before := inventory(t, admin)
			var lower time.Time
			must(t, admin.QueryRowContext(ctx, "SELECT clock_timestamp()").Scan(&lower))
			if name == "CancelDuringCall" {
				err = cancelBlocked(t, ctx, cancel, admin, w, in, f)
			} else {
				err = w.RecordDispatchUncertainty(ctx, in)
			}
			persisted, wantState, uncertain := true, "", false
			switch name {
			case "ForeignLOGIN", "NoWriteACL", "WrongParent":
				persisted, wantState = false, "PWC02"
			case "StaleCAS", "Expired", "ReplacedClaim", "Retired":
				persisted, wantState = false, "PDU02"
			case "JournalFailure":
				persisted, wantState = false, "PDU99"
			case "BeforeCommitError":
				persisted, uncertain = false, true
			case "AfterCommitError", "CancelAfterCommit":
				uncertain = true
			case "DeferredCommitError":
				persisted, uncertain, wantState = false, true, "PIA04"
			case "CancelDuringCall":
				persisted = false
			}
			if wantState != "" {
				if state(err) != wantState {
					t.Fatalf("wrong SQL rejection: want %s, got %v", wantState, err)
				}
			} else if uncertain || name == "CancelDuringCall" {
				cause := injected
				if name == "CancelAfterCommit" || name == "CancelDuringCall" {
					cause = context.Canceled
				}
				if !errors.Is(err, cause) {
					t.Fatalf("lost completion failure: %v", err)
				}
			} else if err != nil {
				t.Fatalf("valid uncertainty write failed: %v", err)
			}
			if errors.Is(err, uncertaintywriter.ErrUnconfirmed) != uncertain {
				t.Fatalf("wrong commit classification: %v", err)
			}
			probeCtx, probeCancel := context.WithTimeout(context.Background(), 3*time.Second)
			defer probeCancel()
			var syncMode, isolation, readOnly, lockTimeout, idleTimeout string
			must(t, pool.QueryRowContext(probeCtx, "SELECT current_setting('synchronous_commit'),current_setting('transaction_isolation'),current_setting('transaction_read_only'),current_setting('lock_timeout'),current_setting('idle_in_transaction_session_timeout')").Scan(&syncMode, &isolation, &readOnly, &lockTimeout, &idleTimeout))
			if !reflect.DeepEqual([]string{syncMode, isolation, readOnly, lockTimeout, idleTimeout}, []string{"off", "serializable", "on", "0", "0"}) {
				t.Fatal("transaction profile leaked into the next pool use")
			}
			f.Lock()
			if f.writes != 1 || f.begins != 1 || !reflect.DeepEqual(f.profile, []string{"on", "read committed", "off", "4s", "10s", role}) {
				t.Fatalf("wrong actual LOGIN/profile/call count: %+v", f)
			}
			wantCommits := 0
			if persisted || uncertain {
				wantCommits = 1
			}
			if f.commits != wantCommits {
				t.Fatal("wrong commit attempt count")
			}
			f.Unlock()
			// A separate current read resolves metadata even after the writer's ctx
			// was cancelled. Both states remain nonterminal and prohibit retry.
			readCtx, readCancel := context.WithTimeout(context.Background(), 3*time.Second)
			defer readCancel()
			if name == "ReplacedClaim" {
				zero, oldErr := q.ReadAttempt(readCtx, d.Key, d.AttemptID)
				if state(oldErr) != "PRA03" || !reflect.DeepEqual(zero, app.AttemptReadResult{}) {
					t.Fatal("old claim read exposed metadata")
				}
				d.Key.Epoch++
			}
			wantPath := d.Name + "-executing.json"
			if persisted {
				wantPath = d.Name + "-uncertain.json"
			}
			data, err = os.ReadFile(filepath.Join("/tmp/uncertainty-fixtures", wantPath))
			must(t, err)
			want, err := finalizationcodec.Decode(data)
			must(t, err)
			want.Work.Key = d.Key
			if name == "Cancelled" {
				want.Work.Operation.State, want.Work.Operation.CancelRequested = app.OperationCancelled, true
			}
			if name == "Superseded" {
				want.Work.Operation.State, want.Work.Operation.Superseded = app.OperationSuperseded, true
			}
			got, err := q.ReadAttempt(readCtx, d.Key, d.AttemptID)
			must(t, err)
			if !reflect.DeepEqual(got.Snapshot, want.Work) || got.Presence != app.AttemptRecorded || !reflect.DeepEqual(got.Attempt, want.Work.Effect.Attempts()[0]) {
				t.Fatal("fresh recovery read differs from typed proposal")
			}
			if _, err := got.Snapshot.Effect.BeginAttempt("recovery-is-not-retry"); !errors.Is(err, effect.ErrRetry) ||
				got.Attempt.Dispatch != effect.MayHaveBeenSent || got.Attempt.State.Terminal() {
				t.Fatal("uncertain recovery gained retry or lost dispatch history")
			}
			after := inventory(t, admin)
			if !persisted {
				if !reflect.DeepEqual(before, after) {
					t.Fatal("rejected/uncommitted write changed raw records")
				}
			} else {
				checkFootprint(t, admin, before, after, d, role, lower)
			}
			if name == "Replay" || name == "AfterCommitError" {
				stable := inventory(t, admin)
				err := w.RecordDispatchUncertainty(readCtx, in)
				if state(err) != "PDU02" || errors.Is(err, uncertaintywriter.ErrUnconfirmed) || !reflect.DeepEqual(stable, inventory(t, admin)) {
					t.Fatalf("explicit replay did not reject without writes: %v", err)
				}
				f.Lock()
				if f.writes != 2 || f.begins != 2 || f.commits != 1 {
					t.Fatal("hidden replay or commit of rejected call")
				}
				f.Unlock()
			}
		})
	}
}

// cancelBlocked waits for a real parent-lock wait before cancelling the caller.
// This tests pool/transaction cleanup, not lost COMMIT or Kubernetes transport.
func cancelBlocked(t *testing.T, ctx context.Context, cancel context.CancelFunc, admin *sql.DB, w *uncertaintywriter.Writer, in uncertaintywriter.Command, f *fault) error {
	t.Helper()
	holdCtx, holdCancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer holdCancel()
	tx, err := admin.BeginTx(holdCtx, nil)
	must(t, err)
	defer tx.Rollback()
	var holder int
	must(t, tx.QueryRowContext(holdCtx, "SELECT pg_backend_pid() FROM read_core.gates WHERE domain_id=$1 AND cluster_id=$2 FOR UPDATE", in.Key.Scope.ControlDomainID, string(in.Gate.Cluster)).Scan(&holder))
	done := make(chan error, 1)
	go func() { done <- w.RecordDispatchUncertainty(ctx, in) }()
	deadline := time.Now().Add(2 * time.Second)
	for {
		var waiting bool
		pid := f.pid.Load()
		if pid != 0 {
			must(t, admin.QueryRowContext(ctx, "SELECT $1=ANY(pg_blocking_pids($2))", holder, pid).Scan(&waiting))
		}
		if waiting {
			t.Logf("confirmed cancellation barrier holder=%d writer=%d", holder, pid)
			break
		}
		if time.Now().After(deadline) {
			cancel()
			t.Fatal("fixture setup: cancellation barrier not confirmed")
		}
		time.Sleep(5 * time.Millisecond)
	}
	cancel()
	select {
	case err = <-done:
		// The independent operator lock is retained until the cancelled writer
		// returns; its context is not cancelled alongside the runtime caller.
		return err
	case <-time.After(3 * time.Second):
		t.Fatal("fixture setup: cancelled writer did not return")
		return nil
	}
}

func canonical(t *testing.T, raw []byte) string {
	t.Helper()
	var value any
	d := json.NewDecoder(bytes.NewReader(raw))
	d.UseNumber()
	must(t, d.Decode(&value))
	data, err := json.Marshal(value)
	must(t, err)
	return string(data)
}

func normalRows(t *testing.T, data []byte) []string {
	t.Helper()
	var rows []json.RawMessage
	must(t, json.Unmarshal(data, &rows))
	result := make([]string, 0, len(rows))
	for _, row := range rows {
		result = append(result, canonical(t, row))
	}
	sort.Strings(result)
	return result
}

// checkFootprint predicts the whole three-table delta from the independent Go
// transition. The other 13 tables and the complete journal prefix must be exact.
func checkFootprint(t *testing.T, admin *sql.DB, before, after map[string]json.RawMessage, d descriptor, role string, lower time.Time) {
	t.Helper()
	match := func(row map[string]json.RawMessage) bool {
		for field, value := range map[string]string{"domain_id": d.Key.Scope.ControlDomainID, "placement_id": d.Key.Scope.PlacementID,
			"operation_id": d.Key.Identity.OperationID, "effect_id": d.Key.Identity.EffectID} {
			var actual string
			must(t, json.Unmarshal(row[field], &actual))
			if actual != value {
				return false
			}
		}
		return true
	}
	for _, table := range []string{"read_core.effects", "read_core.attempts"} {
		var rows []map[string]json.RawMessage
		must(t, json.Unmarshal(before[table], &rows))
		changed := 0
		for _, row := range rows {
			if match(row) {
				changed++
				if table == "read_core.effects" {
					row["version"] = json.RawMessage("4")
				} else {
					row["version"], row["state"] = json.RawMessage("3"), json.RawMessage(`"indeterminate"`)
				}
			}
		}
		data, err := json.Marshal(rows)
		must(t, err)
		if changed != 1 || !reflect.DeepEqual(normalRows(t, data), normalRows(t, after[table])) {
			t.Fatal("uncertainty changed unexpected projection fields")
		}
	}
	var rows, changed []map[string]json.RawMessage
	must(t, json.Unmarshal(before["read_core.journal"], &rows))
	must(t, json.Unmarshal(after["read_core.journal"], &changed))
	var payload json.RawMessage
	for _, row := range changed {
		if match(row) && string(row["seq"]) == "4" {
			payload = row["payload"]
		}
	}
	if payload == nil {
		t.Fatal("uncertainty journal entry missing")
	}
	var actor map[string]json.RawMessage
	must(t, json.Unmarshal(payload, &actor))
	var timestamp time.Time
	must(t, json.Unmarshal(actor["recorded_at"], &timestamp))
	var upper time.Time
	var oid uint32
	must(t, admin.QueryRow("SELECT clock_timestamp(),$1::regrole::oid", role).Scan(&upper, &oid))
	// PG jsonb_build_object serializes the oid type as a JSON string. Compare
	// that exact representation with the independently queried LOGIN OID.
	wantActor := map[string]any{"actor_worker_id": d.Key.WorkerID, "actor_epoch": d.Key.Epoch, "actor_role_oid": fmt.Sprint(oid), "recorded_at": timestamp}
	// PostgreSQL and time.MarshalJSON may format UTC differently; compare time
	// separately, retaining all other actor keys exactly.
	delete(actor, "recorded_at")
	delete(wantActor, "recorded_at")
	actorData, err := json.Marshal(wantActor)
	must(t, err)
	actualActor, err := json.Marshal(actor)
	must(t, err)
	if timestamp.Before(lower) || timestamp.After(upper) || canonical(t, actorData) != canonical(t, actualActor) {
		t.Fatalf("journal lost authenticated actor/time: actor=%s expected=%s recorded=%s lower=%s upper=%s", actualActor, actorData, timestamp, lower, upper)
	}
	input, err := json.Marshal(effect.Input{Event: attempt.DispatchUncertain})
	must(t, err)
	entry := map[string]any{"domain_id": d.Key.Scope.ControlDomainID, "placement_id": d.Key.Scope.PlacementID,
		"operation_id": d.Key.Identity.OperationID, "effect_id": d.Key.Identity.EffectID, "attempt_id": d.AttemptID,
		"seq": 4, "kind": "advance", "attempt_version": 3, "input_value": json.RawMessage(input), "payload": payload}
	encoded, err := json.Marshal(entry)
	must(t, err)
	var added map[string]json.RawMessage
	must(t, json.Unmarshal(encoded, &added))
	rows = append(rows, added)
	data, err := json.Marshal(rows)
	must(t, err)
	if !reflect.DeepEqual(normalRows(t, data), normalRows(t, after["read_core.journal"])) {
		t.Fatal("uncertainty changed journal prefix or appended wrong Input")
	}
	for table := range before {
		if table != "read_core.effects" && table != "read_core.attempts" && table != "read_core.journal" && !reflect.DeepEqual(before[table], after[table]) {
			t.Fatalf("uncertainty changed retained context: %s", table)
		}
	}
}
