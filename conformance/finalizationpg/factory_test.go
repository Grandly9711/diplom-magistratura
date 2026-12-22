// Package finalizationpg is an opt-in, separate driver module. The disposable
// runner executes its compiled test binary inside its own PostgreSQL container.
// Runtime readers use real LOGINs/pgx; only operator hooks create/damage fixtures.
package finalizationpg

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"database/sql/driver"
	"errors"
	"fmt"
	"os"
	"reflect"
	"sort"
	"strings"
	"sync"
	"sync/atomic"
	"testing"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/stdlib"
	contracts "pipeline-tool/conformance/finalizationstore"
	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	"pipeline-tool/internal/adapters/postgresql/finalizationreader"
	app "pipeline-tool/internal/aprime/application"
)

var counter atomic.Int64

// fault synchronizes the next requested driver-side error across connections. Consuming
// the configured fault lets the suite isolate one failure in a real finalization read.
type fault struct {
	sync.Mutex
	next error
}

func (f *fault) take() error { f.Lock(); defer f.Unlock(); e := f.next; f.next = nil; return e }

// faultConnector injects only a driver BeginTx error. It never replaces query
// results, SQL authorization, LOGIN identity or the production read port.
type faultConnector struct {
	driver.Connector
	fault *fault
}

func (c faultConnector) Connect(ctx context.Context) (driver.Conn, error) {
	x, err := c.Connector.Connect(ctx)
	if err != nil {
		return nil, err
	}
	return &faultConn{Conn: x.(*stdlib.Conn), fault: c.fault}, nil
}

// faultConn wraps an actual PostgreSQL connection and inserts the configured
// transaction-start behavior. Subsequent calls still run against the disposable test
// database.
type faultConn struct {
	*stdlib.Conn
	fault *fault
}

func (c *faultConn) BeginTx(ctx context.Context, opts driver.TxOptions) (driver.Tx, error) {
	if err := c.fault.take(); err != nil {
		return nil, err
	}
	return c.Conn.BeginTx(ctx, opts)
}

// fixture owns the disposable database clients, role-specific readers, enrolled anchors
// and baseline table contents. It can change a scoped fact, run the application reader
// and compare the database afterwards for unexpected writes.
type fixture struct {
	t        *testing.T
	admin    *sql.DB
	root     *sql.DB
	database string
	expected app.StoreIdentity
	anchors  map[string]app.WitnessFinalizationSnapshot
	baseline facts
	pools    []*sql.DB
	roles    map[string]string
	fault    fault
}

func openDB(database, user string, injected *fault) (*sql.DB, error) {
	config, err := pgx.ParseConfig("host=/var/run/postgresql port=5432 sslmode=disable")
	if err != nil {
		return nil, err
	}
	config.Database, config.User, config.Password = database, user, ""
	config.RuntimeParams = map[string]string{"application_name": "aprime-finalization-conformance"}
	connector := stdlib.GetConnector(*config)
	if injected != nil {
		connector = faultConnector{Connector: connector, fault: injected}
	}
	db := sql.OpenDB(connector)
	db.SetMaxOpenConns(16)
	return db, nil
}

func check(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func TestPostgreSQLFinalizationReadContract(t *testing.T) {
	if os.Getenv("APRIME_FZ_DISPOSABLE") != "true" || os.Getenv("APRIME_FZ_TOKEN") == "" {
		t.Fatal("runner-owned disposable marker required; no SKIP")
	}
	root, err := openDB("postgres", "postgres", nil)
	check(t, err)
	defer root.Close()
	var token string
	check(t, root.QueryRow("SELECT token FROM public.aprime_finalization_stand").Scan(&token))
	if token != os.Getenv("APRIME_FZ_TOKEN") {
		t.Fatal("disposable marker mismatch")
	}
	contracts.Run(t, func(t *testing.T, seeds []contracts.Seed) contracts.Fixture { return newFixture(t, root, seeds) })
}

func newFixture(t *testing.T, root *sql.DB, seeds []contracts.Seed) contracts.Fixture {
	t.Helper()
	if len(seeds) == 0 {
		t.Fatal("at least one seed required")
	}
	f := &fixture{t: t, root: root, database: fmt.Sprintf("a_prime_test_fz_%d", counter.Add(1)),
		expected: seeds[0].Work.Key.Store, anchors: make(map[string]app.WitnessFinalizationSnapshot), roles: make(map[string]string)}
	_, err := root.Exec("CREATE DATABASE " + f.database + " TEMPLATE a_prime_test_finalization_template")
	check(t, err)
	f.admin, err = openDB(f.database, "postgres", nil)
	check(t, err)
	t.Cleanup(func() {
		for _, p := range f.pools {
			p.Close()
		}
		f.admin.Close()
		_, err := root.Exec("DROP DATABASE " + f.database + " WITH (FORCE)")
		if err != nil {
			t.Error(err)
		}
	})
	for _, seed := range seeds {
		s, err := seed.Snapshot()
		check(t, err)
		data, err := finalizationcodec.Encode(s)
		check(t, err)
		doc := decodeObject(data)
		check(t, f.seed(doc))
		f.anchors[chainID(s.Work.Key)] = s
	}
	f.baseline, err = f.facts(context.Background())
	check(t, err)
	for _, seed := range seeds {
		check(t, f.enroll(context.Background(), seed.Work.Key.WorkerID))
	}
	return contracts.Fixture{
		OpenReader: f.openReader, Inspect: f.inspect,
		ExpireClaim: func(ctx context.Context, key app.AttemptKey) error {
			return f.mutate(ctx, "UPDATE read_core.coordination_scopes SET lease_expires_at='2000-01-01Z' WHERE domain_id=$1 AND scope_id=$2", key.Scope.ControlDomainID, key.Scope.CoordinationID)
		},
		ReplaceClaim: f.replaceClaim, SetOperation: f.setOperation, SetGate: f.setGate, SetJournal: f.setJournal,
		InjectReadError: func(ctx context.Context, err error) error {
			if ctx.Err() != nil {
				return ctx.Err()
			}
			if err == nil {
				return errors.New("non-nil driver fault required")
			}
			f.fault.Lock()
			f.fault.next = err
			f.fault.Unlock()
			return nil
		},
	}
}

func (f *fixture) assertFacts(ctx context.Context) error {
	got, err := f.facts(ctx)
	if err != nil {
		return err
	}
	if !reflect.DeepEqual(got, f.baseline) {
		return errors.New("runtime changed independent raw DB inventory")
	}
	return nil
}

func (f *fixture) mutate(ctx context.Context, statement string, args ...any) error {
	if err := f.assertFacts(ctx); err != nil {
		return err
	}
	if _, err := f.admin.ExecContext(ctx, statement, args...); err != nil {
		return err
	}
	var err error
	f.baseline, err = f.facts(ctx)
	return err
}

func (f *fixture) enroll(ctx context.Context, worker string) error {
	if err := f.assertFacts(ctx); err != nil {
		return err
	}
	if _, ok := f.roles[worker]; ok {
		return nil
	}
	role := fmt.Sprintf("fz_%s_%x", strings.TrimPrefix(f.database, "a_prime_test_"), sha256.Sum256([]byte(worker)))
	role = role[:min(len(role), 60)]
	_, err := f.root.ExecContext(ctx, "CREATE ROLE "+role+" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS; GRANT read_kernel_reader TO "+role+
		"; ALTER ROLE "+role+" SET default_transaction_read_only=off; ALTER ROLE "+role+" SET default_transaction_isolation='serializable'")
	if err != nil {
		return err
	}
	_, err = f.admin.ExecContext(ctx, "INSERT INTO read_security.principals VALUES($1::regrole::oid,$2)", role, worker)
	if err != nil {
		return err
	}
	_, err = f.admin.ExecContext(ctx, "INSERT INTO read_security.scope_grants SELECT $1::regrole::oid,p.domain_id,p.placement_id,p.scope_id FROM read_core.placements p JOIN read_core.coordination_scopes c ON c.domain_id=p.domain_id AND c.scope_id=p.scope_id WHERE c.holder_worker_id=$2", role, worker)
	if err != nil {
		return err
	}
	f.roles[worker] = role
	f.baseline, err = f.facts(ctx)
	return err
}

func (f *fixture) openReader(ctx context.Context, worker string) (app.WitnessFinalizationReader, error) {
	if err := f.enroll(ctx, worker); err != nil {
		return nil, err
	}
	db, err := openDB(f.database, f.roles[worker], &f.fault)
	if err != nil {
		return nil, err
	}
	f.pools = append(f.pools, db)
	return finalizationreader.New(db, f.expected)
}

func (f *fixture) replaceClaim(ctx context.Context, key app.AttemptKey, worker string, epoch int64) error {
	if err := f.mutate(ctx, "UPDATE read_core.coordination_scopes SET holder_worker_id=$1,epoch=$2,lease_expires_at=clock_timestamp()+interval '1 hour' WHERE domain_id=$3 AND scope_id=$4", worker, epoch, key.Scope.ControlDomainID, key.Scope.CoordinationID); err != nil {
		return err
	}
	return f.enroll(ctx, worker)
}

func (f *fixture) setOperation(ctx context.Context, key app.AttemptKey, op app.OperationSnapshot) error {
	return f.mutate(ctx, "UPDATE read_core.operations SET version=$1,state=$2,cancel_requested=$3,superseded=$4,accepted_intent=$5::jsonb WHERE domain_id=$6 AND placement_id=$7 AND operation_id=$8", op.Version, op.State, op.CancelRequested, op.Superseded, jsonText(intent(op.Intent)), key.Scope.ControlDomainID, key.Scope.PlacementID, key.Identity.OperationID)
}

func (f *fixture) setGate(ctx context.Context, g app.GateSnapshot) error {
	return f.mutate(ctx, "UPDATE read_core.gates SET version=$1,admission_epoch=$2,stage=$3,profile_ref=$4,scope_set_version=$5,marker_tail=$6,use_ledger_version=$7,closure=$8::jsonb,incident_ref=$9 WHERE cluster_id=$10 AND domain_id=(SELECT domain_id FROM read_core.control_domains WHERE store_uuid=$11)", g.Generation.Version, g.Generation.AdmissionEpoch, g.Stage, g.ProfileRef, g.ScopeSetVersion, g.MarkerTail, g.UseLedgerVersion, jsonText(g.Closure), g.IncidentRef, g.Key.Cluster, g.Key.Store.UUID)
}

func (f *fixture) setJournal(ctx context.Context, key app.AttemptKey, entries []effectEntry) error {
	return f.replaceJournal(ctx, key, entries)
}

// inspect reads every table, rejects any unaccounted mutation, then represents
// raw facts. Private Plan/Effect anchors are reused ONLY after exact comparisons
// with their raw immutable content/projection; journal is NEVER replayed here.
// Unexpected/unrepresentable rows fail inspection instead of being omitted.
func (f *fixture) inspect(ctx context.Context) ([]contracts.State, error) {
	if err := f.assertFacts(ctx); err != nil {
		return nil, err
	}
	raw, err := f.facts(ctx)
	if err != nil {
		return nil, err
	}
	var result []contracts.State
	for _, e := range raw["effects"] {
		s, expires, err := f.rawState(raw, e)
		if err != nil {
			return nil, err
		}
		var live bool
		if err := f.admin.QueryRowContext(ctx, "SELECT $1::timestamptz>clock_timestamp()", expires).Scan(&live); err != nil {
			return nil, err
		}
		result = append(result, contracts.State{Snapshot: s, LeaseExpiresAt: expires, LeaseLive: live})
	}
	if len(result) != len(f.anchors) {
		return nil, errors.New("unexpected/missing raw Effect")
	}
	sort.Slice(result, func(i, j int) bool {
		return chainID(result[i].Snapshot.Work.Key) < chainID(result[j].Snapshot.Work.Key)
	})
	return result, nil
}
