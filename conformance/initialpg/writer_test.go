// Package initialpg exercises the narrow initial writer with actual PostgreSQL
// LOGINs and pgx. Only the runner/operator seeds records. Driver faults alter
// transaction completion, never SQL results, identity or authorization.
package initialpg

import (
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
	"testing"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/stdlib"
	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	"pipeline-tool/internal/adapters/postgresql/finalizationreader"
	"pipeline-tool/internal/adapters/postgresql/initialwriter"
	app "pipeline-tool/internal/aprime/application"
)

// descriptor locates one generated initial attempt insert case by its attempt key, gate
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
}

// connector wraps the actual PostgreSQL connector for the initial attempt insert
// experiment and propagates the selected fault behavior into each acquired connection.
type connector struct {
	driver.Connector
	f *fault
}

// conn forwards real transaction and statement operations while observing the initial
// attempt insert path. The selected test fault can alter the result seen by the caller.
type conn struct {
	*stdlib.Conn
	f *fault
}

// transaction wraps the initial attempt insert commit so the experiment can control its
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
	return &conn{Conn: x.(*stdlib.Conn), f: c.f}, nil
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
	if strings.Contains(q, "write_api.commit_initial_attempt(") {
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
	config.RuntimeParams = map[string]string{"application_name": "aprime-initial-writer"}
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

func TestInitialWriterPostgreSQL(t *testing.T) {
	if os.Getenv("APRIME_INITIAL_DISPOSABLE") != "true" || os.Getenv("APRIME_INITIAL_TOKEN") == "" {
		t.Fatal("runner-owned disposable marker required; no SKIP")
	}
	root, err := open("postgres", "postgres", nil)
	must(t, err)
	defer root.Close()
	var token string
	must(t, root.QueryRow("SELECT token FROM public.aprime_initial_stand").Scan(&token))
	if token != os.Getenv("APRIME_INITIAL_TOKEN") {
		t.Fatal("disposable marker mismatch")
	}
	data, err := os.ReadFile("/tmp/initial-fixtures/descriptors.json")
	must(t, err)
	var descriptors []descriptor
	must(t, json.Unmarshal(data, &descriptors))
	anchors := map[string]descriptor{}
	for _, d := range descriptors {
		anchors[d.Name] = d
	}
	for n, name := range []string{"Create", "Update", "Closed", "Replay", "ForeignLOGIN", "NoWriteACL", "StaleCAS", "Expired", "JournalFailure", "BeforeCommitError", "AfterCommitError", "CancelAfterCommit", "DeferredCommitError"} {
		t.Run(name, func(t *testing.T) {
			database := fmt.Sprintf("a_prime_test_initial_go_%d", n)
			_, err := root.Exec("CREATE DATABASE " + database + " TEMPLATE a_prime_test_initial_go_template")
			must(t, err)
			admin, err := open(database, "postgres", nil)
			must(t, err)
			defer admin.Close()
			d, role := anchors["create"], "initial_main"
			if name == "Update" {
				d, role = anchors["update"], "initial_update"
			}
			if name == "ForeignLOGIN" {
				role = "initial_foreign"
			}
			if name == "NoWriteACL" {
				role = "initial_no_write"
			}
			if name == "Closed" {
				_, err = admin.Exec("UPDATE read_core.gates SET stage='closed',version=version+1")
				must(t, err)
			}
			if name == "Expired" {
				_, err = admin.Exec("UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()-interval '1 second'")
				must(t, err)
			}
			if name == "JournalFailure" {
				_, err = admin.Exec(`CREATE FUNCTION public.fail_initial_journal() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION USING ERRCODE='PIF01',MESSAGE='injected journal failure'; END $$; CREATE TRIGGER fail_initial BEFORE INSERT ON read_core.journal FOR EACH ROW EXECUTE FUNCTION public.fail_initial_journal()`)
				must(t, err)
			}
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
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
			// Read via a separate uninjected connection, including after cancellation.
			readRole := "initial_main"
			if name == "Update" {
				readRole = "initial_update"
			}
			rp, err := open(database, readRole, nil)
			must(t, err)
			defer rp.Close()
			r, err := finalizationreader.New(rp, d.Key.Store)
			must(t, err)
			w, err := initialwriter.New(pool, d.Key.Store)
			must(t, err)
			in := app.AttemptCommit{Key: d.Key, ExpectedOperationVersion: 10, AttemptID: d.AttemptID}
			if name == "StaleCAS" {
				in.ExpectedOperationVersion++
			}
			before := inventory(t, admin)
			err = w.CommitInitialAttempt(ctx, d.Gate, in)
			persisted, wantState, uncertain := true, "", false
			switch name {
			case "ForeignLOGIN", "NoWriteACL":
				persisted, wantState = false, "PWC02"
			case "StaleCAS", "Expired":
				persisted, wantState = false, "PWC03"
			case "JournalFailure":
				persisted, wantState = false, "PIF01"
			case "BeforeCommitError":
				persisted, uncertain = false, true
			case "AfterCommitError", "CancelAfterCommit":
				uncertain = true
			case "DeferredCommitError":
				persisted, uncertain, wantState = false, true, "PIA04"
			}
			if wantState != "" {
				if state(err) != wantState {
					t.Fatalf("wrong SQL rejection: want %s, got %v", wantState, err)
				}
			} else if uncertain {
				cause := injected
				if name == "CancelAfterCommit" {
					cause = context.Canceled
				}
				if !errors.Is(err, cause) {
					t.Fatalf("lost completion failure: %v", err)
				}
			} else if err != nil {
				t.Fatalf("valid write failed: %v", err)
			}
			if errors.Is(err, initialwriter.ErrUnconfirmed) != uncertain {
				t.Fatalf("wrong commit classification: %v", err)
			}
			var syncMode, isolation, readOnly, lockTimeout, idleTimeout string
			probeCtx, probeCancel := context.WithTimeout(context.Background(), 3*time.Second)
			defer probeCancel()
			must(t, pool.QueryRowContext(probeCtx, "SELECT current_setting('synchronous_commit'),current_setting('transaction_isolation'),current_setting('transaction_read_only'),current_setting('lock_timeout'),current_setting('idle_in_transaction_session_timeout')").Scan(&syncMode, &isolation, &readOnly, &lockTimeout, &idleTimeout))
			if !reflect.DeepEqual([]string{syncMode, isolation, readOnly, lockTimeout, idleTimeout}, []string{"off", "serializable", "on", "0", "0"}) {
				t.Fatal("transaction profile leaked into the next pool use")
			}
			f.Lock()
			if f.writes != 1 || f.begins != 1 || !reflect.DeepEqual(f.profile, []string{"on", "read committed", "off", "3s", "10s", role}) {
				t.Fatalf("wrong actual LOGIN/profile/call count: %+v", f)
			}
			f.Unlock()
			wantPath := d.Name + ".json"
			if persisted {
				wantPath = d.Name + "-proposed.json"
			}
			data, err = os.ReadFile(filepath.Join("/tmp/initial-fixtures", wantPath))
			must(t, err)
			want, err := finalizationcodec.Decode(data)
			must(t, err)
			if name == "Closed" {
				want.Gate.Stage = app.GateClosed
				want.Gate.Generation.Version++
			}
			got, err := r.LoadWitnessFinalization(context.Background(), d.Key, d.Gate, d.AttemptID)
			must(t, err)
			if !reflect.DeepEqual(got, want) {
				t.Fatal("fresh read differs from independent typed proposal")
			}
			after := inventory(t, admin)
			if !persisted {
				if !reflect.DeepEqual(before, after) {
					t.Fatal("rejected/uncommitted write changed raw records")
				}
			} else {
				checkInitialFootprint(t, before, after, d)
				for _, table := range []string{"read_core.effects", "read_core.attempts", "read_core.journal"} {
					if reflect.DeepEqual(before[table], after[table]) {
						t.Fatalf("missing initial write footprint in %s", table)
					}
					delete(before, table)
					delete(after, table)
				}
				if !reflect.DeepEqual(before, after) {
					t.Fatal("initial writer changed retained context or grants")
				}
				var actor, worker string
				var epoch int64
				must(t, admin.QueryRow("SELECT (payload->>'actor_role_oid')::oid::regrole::text,payload->>'actor_worker_id',(payload->>'actor_epoch')::bigint FROM read_core.journal").Scan(&actor, &worker, &epoch))
				if actor != role || worker != d.Key.WorkerID || epoch != d.Key.Epoch {
					t.Fatal("journal lost original authenticated actor")
				}
			}
			if name == "Replay" || name == "AfterCommitError" {
				stable := inventory(t, admin)
				err := w.CommitInitialAttempt(context.Background(), d.Gate, in)
				if state(err) != "PWC03" || errors.Is(err, initialwriter.ErrUnconfirmed) || !reflect.DeepEqual(stable, inventory(t, admin)) {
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

// checkInitialFootprint checks all neighboring Effect counters as well as the
// row counts. The existing typed read checks every Attempt and journal field;
// audit-only actor fields are checked separately against the actual LOGIN.
func checkInitialFootprint(t *testing.T, before, after map[string]json.RawMessage, d descriptor) {
	t.Helper()
	var rows []map[string]json.RawMessage
	must(t, json.Unmarshal(before["read_core.effects"], &rows))
	changed := 0
	for _, row := range rows {
		var domain, placement, operation, effect string
		must(t, json.Unmarshal(row["domain_id"], &domain))
		must(t, json.Unmarshal(row["placement_id"], &placement))
		must(t, json.Unmarshal(row["operation_id"], &operation))
		must(t, json.Unmarshal(row["effect_id"], &effect))
		if domain == d.Key.Scope.ControlDomainID && placement == d.Key.Scope.PlacementID && operation == d.Key.Identity.OperationID && effect == d.Key.Identity.EffectID {
			if string(row["version"]) != "0" {
				t.Fatal("fixture Effect was not empty")
			}
			row["version"] = json.RawMessage("1")
			changed++
		}
	}
	data, err := json.Marshal(rows)
	must(t, err)
	if changed != 1 || !reflect.DeepEqual(normalRows(t, data), normalRows(t, after["read_core.effects"])) {
		t.Fatal("changed unexpected Effect counter/metadata")
	}
	for _, table := range []string{"read_core.attempts", "read_core.journal"} {
		if len(normalRows(t, before[table])) != 0 || len(normalRows(t, after[table])) != 1 {
			t.Fatal("wrong initial Attempt/journal footprint")
		}
	}
}

func normalRows(t *testing.T, data []byte) []string {
	t.Helper()
	var rows []map[string]json.RawMessage
	must(t, json.Unmarshal(data, &rows))
	var result []string
	for _, row := range rows {
		b, err := json.Marshal(row)
		must(t, err)
		result = append(result, string(b))
	}
	sort.Strings(result)
	return result
}

// inventory observes all 16 fixture tables as operator. Runtime read filtering
// cannot hide a changed lease, neighboring record or unauthorized grant here.
func inventory(t *testing.T, db *sql.DB) map[string]json.RawMessage {
	t.Helper()
	var fields []string
	for _, name := range []string{"control_domains", "physical_clusters", "gates", "coordination_scopes", "placements", "operations", "plans", "effects", "attempts", "journal", "completions", "projection_verifications", "projection_signature_checks", "principals", "scope_grants", "write_scope_grants"} {
		schema := "read_core."
		if name == "principals" || name == "scope_grants" || name == "write_scope_grants" {
			schema = "read_security."
		}
		table := schema + name
		fields = append(fields, "'"+table+"',(SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text),'[]'::jsonb) FROM "+table+" t)")
	}
	var data []byte
	must(t, db.QueryRow("SELECT jsonb_build_object("+strings.Join(fields, ",")+")").Scan(&data))
	var result map[string]json.RawMessage
	must(t, json.Unmarshal(data, &result))
	return result
}
