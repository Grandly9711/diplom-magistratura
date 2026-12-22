// Package attemptpg runs the real historical Attempt reader on its runner's
// disposable PostgreSQL. Privileged fixture changes are separate from LOGIN
// reads; completion faults wrap a real driver transaction, never SQL results.
package attemptpg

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
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/stdlib"
	"pipeline-tool/internal/adapters/postgresql/attemptreader"
	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	"pipeline-tool/internal/adapters/postgresql/initialwriter"
	app "pipeline-tool/internal/aprime/application"
)

// scenario identifies a generated database history by its lookup key, selected attempt ID
// and optional predecessor. The reader suite uses these identifiers to relate the
// returned snapshot to a particular fixture.
type scenario struct {
	Name, AttemptID, PriorID string
	Key                      app.AttemptKey
}

var completionError = errors.New("injected after actual COMMIT")

// observations captures actual server profile/LOGIN. A one-shot completion fault
// occurs after the wrapped PostgreSQL COMMIT; it supplies no fabricated rows.
type observations struct {
	sync.Mutex
	profile    []string
	queries    int
	failCommit bool
	pid        atomic.Uint32
}

// connector wraps the real PostgreSQL driver connector so the harness can observe
// statements on connections opened by database/sql during an attempt read.
type connector struct {
	driver.Connector
	o *observations
}

// conn forwards the reader's real database operations and exposes transaction start and
// the scoped SELECT to the test observer. This allows the test to count the business
// reads independently of connection setup.
type conn struct {
	*stdlib.Conn
	o *observations
}

// transaction forwards the read transaction's commit and exposes its result to the
// observer. The harness can distinguish a confirmed snapshot from a read that could not
// confirm commit.
type transaction struct {
	driver.Tx
	o *observations
}

func (c connector) Connect(ctx context.Context) (driver.Conn, error) {
	x, err := c.Connector.Connect(ctx)
	if err != nil {
		return nil, err
	}
	pg := x.(*stdlib.Conn)
	c.o.pid.Store(pg.Conn().PgConn().PID())
	return &conn{pg, c.o}, nil
}
func (c *conn) BeginTx(ctx context.Context, opts driver.TxOptions) (driver.Tx, error) {
	tx, err := c.Conn.BeginTx(ctx, opts)
	if err != nil {
		return nil, err
	}
	return transaction{tx, c.o}, nil
}
func (c *conn) QueryContext(ctx context.Context, q string, args []driver.NamedValue) (driver.Rows, error) {
	if strings.Contains(q, "read_api.load_attempt_document(") {
		var isolation, readOnly, role string
		if err := c.Conn.Conn().QueryRow(ctx, "SELECT current_setting('transaction_isolation'),current_setting('transaction_read_only'),session_user").Scan(&isolation, &readOnly, &role); err != nil {
			return nil, err
		}
		c.o.Lock()
		c.o.queries++
		c.o.profile = []string{isolation, readOnly, role}
		c.o.Unlock()
	}
	return c.Conn.QueryContext(ctx, q, args)
}
func (t transaction) Commit() error {
	if err := t.Tx.Commit(); err != nil {
		return err
	}
	t.o.Lock()
	fail := t.o.failCommit
	t.o.failCommit = false
	t.o.Unlock()
	if fail {
		return completionError
	}
	return nil
}
func open(database, role string, o *observations) (*sql.DB, error) {
	config, err := pgx.ParseConfig("host=/var/run/postgresql port=5432 sslmode=disable")
	if err != nil {
		return nil, err
	}
	config.Database, config.User, config.Password = database, role, ""
	config.RuntimeParams = map[string]string{"application_name": "aprime-attempt-read"}
	var c driver.Connector = stdlib.GetConnector(*config)
	if o != nil {
		c = connector{c, o}
	}
	db := sql.OpenDB(c)
	db.SetMaxOpenConns(1)
	return db, nil
}
func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}
func sqlstate(err error) string {
	var s interface{ SQLState() string }
	if errors.As(err, &s) {
		return s.SQLState()
	}
	return ""
}
func load(t *testing.T, name string) app.WitnessFinalizationSnapshot {
	t.Helper()
	data, err := os.ReadFile(filepath.Join("/tmp/attempt-fixtures", name+".json"))
	must(t, err)
	s, err := finalizationcodec.Decode(data)
	must(t, err)
	return s
}

func TestAttemptReaderPostgreSQL(t *testing.T) {
	if os.Getenv("APRIME_ATTEMPT_DISPOSABLE") != "true" || os.Getenv("APRIME_ATTEMPT_TOKEN") == "" {
		t.Fatal("runner-owned disposable marker required; no SKIP")
	}
	root, err := open("postgres", "postgres", nil)
	must(t, err)
	defer root.Close()
	var token string
	must(t, root.QueryRow("SELECT token FROM public.aprime_attempt_stand").Scan(&token))
	if token != os.Getenv("APRIME_ATTEMPT_TOKEN") {
		t.Fatal("disposable marker mismatch")
	}
	data, err := os.ReadFile("/tmp/attempt-fixtures/catalog.json")
	must(t, err)
	var catalog []scenario
	must(t, json.Unmarshal(data, &catalog))
	for n, c := range catalog {
		t.Run(c.Name, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
			defer cancel()
			database := fmt.Sprintf("a_prime_test_attempt_%d", n)
			admin, err := open(database, "postgres", nil)
			must(t, err)
			defer admin.Close()
			want := load(t, c.Name+".expected").Work
			role := "attempt_main"
			if c.Name == "Update" {
				role = "attempt_update"
			}
			if c.Name == "ForeignLOGIN" || c.Name == "ForeignDomain" {
				role = "attempt_foreign"
			}
			if c.Name == "Expired" {
				_, err = admin.ExecContext(ctx, "UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()-interval '1 hour'")
				must(t, err)
			}
			if c.Name == "ReplacedClaim" {
				_, err = admin.ExecContext(ctx, "UPDATE read_core.coordination_scopes SET holder_worker_id='new-worker',epoch=epoch+1 WHERE domain_id=$1 AND scope_id=$2", c.Key.Scope.ControlDomainID, c.Key.Scope.CoordinationID)
				must(t, err)
			}
			if c.Name == "MissingEffect" {
				_, err = admin.ExecContext(ctx, "DELETE FROM read_core.effects WHERE domain_id=$1 AND effect_id=$2", c.Key.Scope.ControlDomainID, c.Key.Identity.EffectID)
				must(t, err)
			}
			if c.Name == "ZeroCompletion" {
				_, err = admin.ExecContext(ctx, "INSERT INTO read_core.completions(domain_id,placement_id,operation_id,effect_id,attempt_id,version,actor_worker_id,actor_epoch,payload) SELECT domain_id,placement_id,operation_id,effect_id,attempt_id,1,'initial-worker',7,'{}' FROM read_core.attempts WHERE attempt_id='00000000-0000-0000-0000-000000000000'")
				must(t, err)
			}
			if c.Name == "AmbiguousWrite" {
				wf := &observations{failCommit: true}
				wp, err := open(database, "attempt_writer", wf)
				must(t, err)
				defer wp.Close()
				w, err := initialwriter.New(wp, c.Key.Store)
				must(t, err)
				s := load(t, c.Name+".expected")
				err = w.CommitInitialAttempt(ctx, s.Gate.Key, app.AttemptCommit{Key: c.Key, ExpectedOperationVersion: 10, AttemptID: c.AttemptID})
				if !errors.Is(err, completionError) || !errors.Is(err, initialwriter.ErrUnconfirmed) {
					t.Fatalf("ambiguous proposal lost error: %v", err)
				}
			}
			o := &observations{failCommit: c.Name == "CommitError"}
			pool, err := open(database, role, o)
			must(t, err)
			defer pool.Close()
			r, err := attemptreader.New(pool, c.Key.Store)
			must(t, err)
			q, err := app.NewAttemptQueryService(r, c.Key.Store)
			must(t, err)
			if c.Name == "PrivateTables" {
				for _, text := range []string{"SELECT * FROM read_core.effects", "UPDATE read_core.effects SET version=version+1", "SET ROLE read_kernel_owner"} {
					_, err := pool.ExecContext(ctx, text)
					if sqlstate(err) != "42501" {
						t.Fatalf("private authority exposed: %v", err)
					}
				}
			}
			before := inventory(t, admin)
			key := c.Key
			if c.Name == "WrongScope" {
				key.Scope.CoordinationID = "00000000-0000-4000-8000-000000009999"
			}
			if c.Name == "WrongPlan" {
				key.Identity.PlanID = "00000000-0000-4000-8000-000000009998"
			}
			if c.Name == "Snapshot" {
				snapshotRace(t, ctx, admin, pool, q, o, c)
				return
			}
			got, err := q.ReadAttempt(ctx, key, c.AttemptID)
			bad := c.Name == "ForeignLOGIN" || c.Name == "WrongScope" || c.Name == "WrongPlan" || c.Name == "MissingEffect" || c.Name == "ReplacedClaim" || c.Name == "CorruptHistory" || c.Name == "CommitError"
			if bad {
				if err == nil || !reflect.DeepEqual(got, app.AttemptReadResult{}) {
					t.Fatalf("read failure returned usable metadata: %v", err)
				}
				if c.Name == "CommitError" && !errors.Is(err, completionError) {
					t.Fatalf("commit failure not exercised: %v", err)
				}
				if c.Name == "CorruptHistory" && !errors.Is(err, finalizationcodec.ErrDocument) {
					t.Fatalf("corrupt history failed for another reason: %v", err)
				}
				if c.Name != "CorruptHistory" && c.Name != "CommitError" && sqlstate(err) != "PRA03" {
					t.Fatalf("wrong authority/context refusal: %v", err)
				}
			} else {
				if err != nil {
					t.Fatalf("valid historical read refused: %v", err)
				}
				if !reflect.DeepEqual(got.Snapshot, want) || (c.Name == "Empty") != (got.Presence == app.AttemptNotRecorded) {
					t.Fatal("historical read differs from typed original context/history")
				}
			}
			o.Lock()
			if o.queries != 1 || !reflect.DeepEqual(o.profile, []string{"read committed", "on", role}) {
				t.Fatalf("wrong actual LOGIN/profile/query count: %+v", o)
			}
			o.Unlock()
			if !reflect.DeepEqual(before, inventory(t, admin)) {
				t.Fatal("historical read changed private records")
			}
			// The one-connection pool must become usable after every outcome.
			var isolation, readOnly string
			probe, done := context.WithTimeout(ctx, 2*time.Second)
			defer done()
			must(t, pool.QueryRowContext(probe, "SELECT current_setting('transaction_isolation'),current_setting('transaction_read_only')").Scan(&isolation, &readOnly))
			if isolation != "serializable" || readOnly != "off" {
				t.Fatal("read transaction/profile leaked into the pool")
			}
			if !bad {
				missing, err := q.ReadAttempt(ctx, key, "missing opaque attempt")
				must(t, err)
				if missing.Presence != app.AttemptNotRecorded || !reflect.DeepEqual(missing.Snapshot, want) {
					t.Fatal("missing ID erased history or became proof of absence")
				}
				if c.PriorID != "" {
					prior, err := q.ReadAttempt(ctx, key, c.PriorID)
					must(t, err)
					if prior.Presence != app.AttemptRecorded {
						t.Fatal("lost earlier Attempt")
					}
				}
			}
			if c.Name == "ReplacedClaim" {
				np, err := open(database, "attempt_new", nil)
				must(t, err)
				defer np.Close()
				nr, err := attemptreader.New(np, key.Store)
				must(t, err)
				nextKey := key
				nextKey.WorkerID, nextKey.Epoch = "new-worker", nextKey.Epoch+1
				next, err := nr.LoadAttempt(ctx, nextKey)
				must(t, err)
				want.Key = nextKey
				if !reflect.DeepEqual(next, want) || !reflect.DeepEqual(before, inventory(t, admin)) {
					t.Fatal("new claim lost original history or changed records")
				}
			}
		})
	}
}

// snapshotRace changes fixture membership/context only after a server-confirmed
// barrier following parent resolution. This is operator fault injection, not an
// implementation of the production registration/membership change protocol.
func snapshotRace(t *testing.T, ctx context.Context, admin, pool *sql.DB, q *app.AttemptQueryService, o *observations, c scenario) {
	t.Helper()
	lock, err := admin.Conn(ctx)
	must(t, err)
	defer lock.Close()
	defer lock.ExecContext(context.Background(), "SELECT pg_advisory_unlock(97311,1)")
	var holder int
	must(t, lock.QueryRowContext(ctx, "SELECT pg_backend_pid()").Scan(&holder))
	_, err = lock.ExecContext(ctx, "SELECT pg_advisory_lock(97311,1)")
	must(t, err)
	must(t, pool.PingContext(ctx))
	// result carries the snapshot or error returned by the asynchronous database read
	// while the harness controls the lock that can delay it.
	type result struct {
		value app.AttemptReadResult
		err   error
	}
	done := make(chan result, 1)
	go func() {
		v, e := q.ReadAttempt(ctx, c.Key, c.AttemptID)
		done <- result{v, e}
	}()
	deadline := time.Now().Add(4 * time.Second)
	confirmed := false
	for time.Now().Before(deadline) {
		var blocked bool
		must(t, lock.QueryRowContext(ctx, "SELECT $1::integer=ANY(pg_blocking_pids($2))", holder, int(o.pid.Load())).Scan(&blocked))
		if blocked {
			confirmed = true
			break
		}
		time.Sleep(10 * time.Millisecond)
	}
	if !confirmed {
		t.Fatal("fixture setup: parent-resolution server barrier absent")
	}
	t.Logf("confirmed parent snapshot barrier holder=%d waiter=%d", holder, o.pid.Load())
	next := load(t, "Snapshot.next")
	fields := next.Work.Plan.Metadata().Target.Fields()
	// The holder connection performs the atomic operator change while retaining
	// its session advisory lock. Private runtime roles cannot make this change.
	tx, err := lock.BeginTx(ctx, nil)
	must(t, err)
	defer tx.Rollback()
	_, err = tx.ExecContext(ctx, "UPDATE read_core.placements SET cluster_id=$1 WHERE domain_id=$2 AND placement_id=$3", string(next.Gate.Key.Cluster), c.Key.Scope.ControlDomainID, c.Key.Scope.PlacementID)
	must(t, err)
	_, err = tx.ExecContext(ctx, "UPDATE read_core.plans SET payload=jsonb_set(payload,'{Intent,Target,ClusterIdentity}',to_jsonb($1::text)) WHERE domain_id=$2 AND placement_id=$3", fields.ClusterIdentity, c.Key.Scope.ControlDomainID, c.Key.Scope.PlacementID)
	must(t, err)
	_, err = tx.ExecContext(ctx, "UPDATE read_core.operations SET version=version+1,accepted_intent=jsonb_set(accepted_intent,'{Target,ClusterIdentity}',to_jsonb($1::text)) WHERE domain_id=$2 AND placement_id=$3", fields.ClusterIdentity, c.Key.Scope.ControlDomainID, c.Key.Scope.PlacementID)
	must(t, err)
	must(t, tx.Commit())
	_, err = lock.ExecContext(ctx, "SELECT pg_advisory_unlock(97311,1)")
	must(t, err)
	select {
	case first := <-done:
		if first.err != nil || !reflect.DeepEqual(first.value.Snapshot, load(t, "Snapshot.expected").Work) {
			t.Fatalf("snapshot read lost statement context: %v", first.err)
		}
	case <-ctx.Done():
		t.Fatal("fixture setup: snapshot read did not finish")
	}
	// Release the single admin connection before the generic operator inventory.
	must(t, lock.Close())
	before := inventory(t, admin)
	got, err := q.ReadAttempt(ctx, c.Key, c.AttemptID)
	must(t, err)
	if !reflect.DeepEqual(got.Snapshot, next.Work) || !reflect.DeepEqual(before, inventory(t, admin)) {
		t.Fatal("fresh read retained old parent/context or changed records")
	}
}
