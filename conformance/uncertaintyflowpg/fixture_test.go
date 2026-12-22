// Package uncertaintyflowpg tests application orchestration on PostgreSQL.
// This fixture reuses the uncertainty-writer fault/footprint design in a separate
// module so the previously reviewed source and evidence stay byte-identical.
package uncertaintyflowpg

import (
	"bytes"
	"context"
	"database/sql"
	"database/sql/driver"
	"encoding/json"
	"errors"
	"fmt"
	"reflect"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/stdlib"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// descriptor locates one generated uncertainty workflow case by its attempt key, gate and
// attempt ID. The fixture supplies it independently of the SQL response being checked.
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

// connector wraps the actual PostgreSQL connector for the uncertainty workflow experiment
// and propagates the selected fault behavior into each acquired connection.
type connector struct {
	driver.Connector
	f *fault
}

// conn forwards real transaction and statement operations while observing the uncertainty
// workflow path. The selected test fault can alter the result seen by the caller.
type conn struct {
	*stdlib.Conn
	f *fault
}

// transaction wraps the uncertainty workflow commit so the experiment can control its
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
