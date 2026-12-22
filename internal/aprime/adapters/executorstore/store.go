// Package executorstore owns primary mTLS transactions for the gate PEP profile.
// The optional admitted marker API requires the explicit operationstore 015
// bridge; it never enrolls a cluster, creates a plan or grants a physical send.
package executorstore

import (
	"context"
	"crypto/tls"
	"encoding/json"
	"errors"
	"net"
	"os"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/application/releaseauth"
)

// ErrStore conveys no grant; callers must not retry an ambiguous consume COMMIT.
var ErrStore = errors.New("executor: primary gate transaction refused or unconfirmed")

const bootstrap = "host=127.0.0.1 port=1 user=unused dbname=unused password=unused servicefile=/dev/null passfile=/dev/null sslmode=disable sslcert='' sslkey='' sslrootcert='' sslpassword='' connect_timeout=5 target_session_attrs=any options='' application_name=aprime-executor timezone=UTC min_protocol_version=3.0 max_protocol_version=3.0 channel_binding=disable require_auth=none sslnegotiation=postgres krbsrvname='' krbspn=''"

// Options binds the executor to an explicitly provisioned PostgreSQL address, port,
// database, login and mTLS configuration. [Connect] requires a numeric host and checks
// the trust settings before opening the connection.
type Options struct {
	Address        string
	Port           uint16
	Database, User string
	TLS            *tls.Config
}

// Store implements the executor ledger over one PostgreSQL connection owned by this
// adapter. Calls must be serialized. Reconnecting or replaying an uncertain consume would
// change the meaning of a dispatch decision, so the caller receives the transaction
// error.
type Store struct{ conn *pgx.Conn }

var _ executor.Ledger = (*Store)(nil)

// Connect rejects ambient libpq authority before parsing a fixed bootstrap DSN.
func Connect(ctx context.Context, o Options) (*Store, error) {
	for _, entry := range os.Environ() {
		k, v, _ := strings.Cut(entry, "=")
		if strings.HasPrefix(k, "PG") && v != "" {
			return nil, ErrStore
		}
	}
	if net.ParseIP(o.Address) == nil || o.Port == 0 || o.User == "" || o.Database == "" || strings.ContainsAny(o.User+o.Database, "\x00\r\n") || o.TLS == nil || o.TLS.InsecureSkipVerify || o.TLS.RootCAs == nil || o.TLS.VerifyConnection == nil || o.TLS.ServerName == "" || len(o.TLS.Certificates) == 0 {
		return nil, ErrStore
	}
	cfg, err := pgx.ParseConfig(bootstrap)
	if err != nil {
		return nil, ErrStore
	}
	cfg.Host, cfg.Port, cfg.User, cfg.Database, cfg.Password = o.Address, o.Port, o.User, o.Database, ""
	cfg.TLSConfig, cfg.Fallbacks = o.TLS.Clone(), nil
	cfg.ValidateConnect, cfg.AfterConnect, cfg.AfterNetConnect = nil, nil, nil
	cfg.OAuthTokenProvider = nil
	cfg.ConnectTimeout = 5 * time.Second
	cfg.RuntimeParams = map[string]string{"application_name": "aprime-executor/v1", "TimeZone": "UTC", "search_path": "pg_catalog,pg_temp", "statement_timeout": "10000", "lock_timeout": "3000", "idle_in_transaction_session_timeout": "5000", "synchronous_commit": "on"}
	cfg.MaxProtocolMessageBodyLen = 4194304
	cfg.DefaultQueryExecMode = pgx.QueryExecModeExec
	conn, err := pgx.ConnectConfig(ctx, cfg)
	if err != nil {
		return nil, ErrStore
	}
	return &Store{conn}, nil
}

// Close releases the connection without replaying a consumption.
func (s *Store) Close(ctx context.Context) error {
	if s == nil || s.conn == nil {
		return nil
	}
	return s.conn.Close(ctx)
}

// queryer is the single-row SQL capability needed to sample the database clock. A
// connection or transaction can provide it, keeping clock reads in the database context
// chosen for this operation.
type queryer interface {
	QueryRow(context.Context, string, ...any) pgx.Row
}

// clock obtains executor time from PostgreSQL through the supplied queryer. This ties
// lease comparisons to a database clock and lets a failed read stop a time-dependent
// decision.
type clock struct{ q queryer }

// Now reads PostgreSQL clock_timestamp and normalizes the successful result to UTC. A
// query or scan failure yields a zero time and ErrStore.
func (c clock) Now(ctx context.Context) (time.Time, error) {
	var now time.Time
	if c.q.QueryRow(ctx, "SELECT clock_timestamp()").Scan(&now) != nil {
		return time.Time{}, ErrStore
	}
	return now.UTC(), nil
}

// Now is primary DB wall time, not a transaction-start timestamp or NTP attestation.
func (s *Store) Now(ctx context.Context) (time.Time, error) {
	if s == nil || s.conn == nil {
		return time.Time{}, ErrStore
	}
	return (clock{s.conn}).Now(ctx)
}

func read(ctx context.Context, q queryer, e executor.Expected) (executor.Snapshot, error) {
	var raw []byte
	g := e.Marker.Gate
	if q.QueryRow(ctx, "SELECT aprime_gate_api.read_executor_dispatch($1::uuid,$2::integer,$3::integer,$4::uuid,$5::uuid)", g.Store.UUID, g.Store.SchemaVersion, g.Store.CanonicalizationVersion, string(g.Cluster), e.Marker.MarkerID).Scan(&raw) != nil || len(raw) > 4194304 {
		return executor.Snapshot{}, ErrStore
	}
	var wire struct {
		Binding struct {
			GuardDecision                  string
			Command                        executor.Command
			Template                       []byte
			Release                        releaseauth.Material
			GuardNotAfter, SessionNotAfter time.Time
		}
		GateStage                                                         string
		CurrentGeneration                                                 struct{ Version, AdmissionEpoch int64 }
		CurrentRosterVersion, CurrentClusterGeneration                    int64
		CurrentWorker                                                     string
		CurrentEpoch                                                      int64
		ProfileRef, QualificationRef, IncidentRef, UseState, InvocationID string
		LeaseUntil                                                        time.Time
	}
	if json.Unmarshal(raw, &wire) != nil {
		return executor.Snapshot{}, ErrStore
	}
	wire.Binding.Command.Context.Intent.Template = wire.Binding.Template
	var snapshot executor.Snapshot
	snapshot.Marker = e.Marker
	snapshot.Command = wire.Binding.Command
	snapshot.CurrentGeneration.Version = wire.CurrentGeneration.Version
	snapshot.CurrentGeneration.AdmissionEpoch = wire.CurrentGeneration.AdmissionEpoch
	snapshot.GateStage = app.GateStage(wire.GateStage)
	snapshot.CurrentRosterVersion = wire.CurrentRosterVersion
	snapshot.CurrentClusterGeneration = wire.CurrentClusterGeneration
	snapshot.CurrentWorker = wire.CurrentWorker
	snapshot.CurrentEpoch = wire.CurrentEpoch
	snapshot.ProfileRef = wire.ProfileRef
	snapshot.QualificationRef = wire.QualificationRef
	snapshot.IncidentRef = wire.IncidentRef
	snapshot.UseState = app.DispatchUseState(wire.UseState)
	snapshot.InvocationID = wire.InvocationID
	snapshot.LeaseUntil = wire.LeaseUntil
	snapshot.GuardNotAfter = wire.Binding.GuardNotAfter
	snapshot.GuardDecision = wire.Binding.GuardDecision
	snapshot.SessionNotAfter = wire.Binding.SessionNotAfter
	snapshot.Release = wire.Binding.Release
	return snapshot, nil
}

// Consume holds the parent lock across real PEP checks and appends one use event.
// It returns nil only after confirmed COMMIT, never on replay or a lost response.
func (s *Store) Consume(ctx context.Context, e executor.Expected, check func(context.Context, executor.Snapshot, executor.Clock) error) error {
	if s == nil || s.conn == nil || check == nil {
		return ErrStore
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return ErrStore
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	snapshot, err := read(ctx, tx, e)
	if err != nil {
		return err
	}
	if err = check(ctx, snapshot, clock{tx}); err != nil {
		return err
	}
	g := e.Marker.Gate
	var data []byte
	if tx.QueryRow(ctx, "SELECT aprime_gate_api.consume_dispatch_use($1::uuid,$2::integer,$3::integer,$4::uuid,$5::uuid,$6::text)", g.Store.UUID, g.Store.SchemaVersion, g.Store.CanonicalizationVersion, string(g.Cluster), e.Marker.MarkerID, e.InvocationID).Scan(&data) != nil {
		return ErrStore
	}
	var receipt struct {
		State        string `json:"state"`
		InvocationID string `json:"invocation_id"`
	}
	if json.Unmarshal(data, &receipt) != nil || receipt.State != "use_authorized" || receipt.InvocationID != e.InvocationID {
		return ErrStore
	}
	if tx.Commit(ctx) != nil {
		return ErrStore
	}
	return nil
}

// Recheck reads the same consumed invocation without reissuing its capability.
func (s *Store) Recheck(ctx context.Context, e executor.Expected) (executor.Snapshot, error) {
	if s == nil || s.conn == nil {
		return executor.Snapshot{}, ErrStore
	}
	return read(ctx, s.conn, e)
}

// CommitAdmittedMarker records the joined write-ahead marker for a prepared
// Attempt using the separate executor LOGIN. It confirms one primary COMMIT
// before returning a marker reference, which is metadata, never a send right.
// Any uncertain COMMIT returns zero and stops; Execute must subsequently perform
// its own fresh consume and real checks. No reconnect or retry occurs here.
func (s *Store) CommitAdmittedMarker(ctx context.Context, gate app.GateKey, attempt string, reservedVersion int64) (app.DispatchMarkerRef, error) {
	if s == nil || s.conn == nil || attempt == "" || reservedVersion < 1 || gate.Store.UUID == "" || gate.Cluster == "" {
		return app.DispatchMarkerRef{}, ErrStore
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return app.DispatchMarkerRef{}, ErrStore
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	var data []byte
	if tx.QueryRow(ctx, "SELECT pipeline_api.commit_admitted_dispatch($1::uuid,$2::integer,$3::integer,$4::uuid,$5::uuid,$6::bigint)", gate.Store.UUID, gate.Store.SchemaVersion, gate.Store.CanonicalizationVersion, string(gate.Cluster), attempt, reservedVersion).Scan(&data) != nil {
		return app.DispatchMarkerRef{}, ErrStore
	}
	var receipt struct {
		MarkerID string `json:"marker_id"`
	}
	if json.Unmarshal(data, &receipt) != nil || len(receipt.MarkerID) != 36 {
		return app.DispatchMarkerRef{}, ErrStore
	}
	if tx.Commit(ctx) != nil {
		return app.DispatchMarkerRef{}, ErrStore
	}
	return app.DispatchMarkerRef{Gate: gate, MarkerID: receipt.MarkerID}, nil
}
