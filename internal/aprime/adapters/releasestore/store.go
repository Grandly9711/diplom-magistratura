// Package releasestore implements the context-preserving admission transaction
// on one explicit mTLS PostgreSQL connection. It neither selects trust keys nor
// retries a failed write/COMMIT. LOGINs retain separate SQL capabilities.
package releasestore

import (
	"context"
	"crypto/tls"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net"
	"os"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	app "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/application/releaseauth"
)

// ErrStore refuses a connection/gateway/transaction failure without exposing
// credentials. Callers must reconcile an uncertain commit, never automatically retry.
var ErrStore = errors.New("release admission store unavailable or request refused")

const bootstrapDSN = "host=127.0.0.1 port=1 user=unused dbname=unused password=unused servicefile=/dev/null passfile=/dev/null sslmode=disable sslcert='' sslkey='' sslrootcert='' sslpassword='' connect_timeout=5 target_session_attrs=any options='' application_name=aprime-release-admission timezone=UTC min_protocol_version=3.0 max_protocol_version=3.0 channel_binding=disable require_auth=none sslnegotiation=postgres krbsrvname='' krbspn=''"

// Options belongs to composition, never an envelope or intent. The explicit IP,
// mTLS identity and purpose are fixed for the lifetime of this one-shot Store.
type Options struct {
	Address                 string
	Port                    uint16
	Database, User, Purpose string
	TLS                     *tls.Config
}

// Store owns one non-concurrent connection. Authorizer, intake and Guard receive
// different instances/LOGINs; possessing this Go value does not grant a SQL role.
type Store struct {
	conn    *pgx.Conn
	purpose string
}

var _ app.Store = (*Store)(nil)

// Connect rejects libpq environment authority and opens exactly one pinned TLS
// endpoint, with no DSN, fallback host, password/service file or reconnect loop.
func Connect(ctx context.Context, o Options) (*Store, error) {
	if o.Purpose == "retain" || o.Purpose == "workload-planner" {
		return nil, ErrStore
	}
	cfg, err := configuration(o)
	if err != nil {
		return nil, err
	}
	conn, err := pgx.ConnectConfig(ctx, cfg)
	if err != nil {
		return nil, ErrStore
	}
	return &Store{conn, o.Purpose}, nil
}
func configuration(o Options) (*pgx.ConnConfig, error) {
	for _, entry := range os.Environ() {
		key, value, _ := strings.Cut(entry, "=")
		if strings.HasPrefix(key, "PG") && value != "" {
			return nil, ErrStore
		}
	}
	if net.ParseIP(o.Address) == nil || o.Port == 0 || o.User == "" || o.Database == "" || strings.ContainsAny(o.User+o.Database, "\x00\r\n") ||
		(o.Purpose != "authorizer" && o.Purpose != "intake" && o.Purpose != "guard" && o.Purpose != "retain" && o.Purpose != "workload-planner") || o.TLS == nil || o.TLS.InsecureSkipVerify || o.TLS.VerifyConnection == nil || o.TLS.RootCAs == nil || o.TLS.ServerName == "" || len(o.TLS.Certificates) == 0 {
		return nil, ErrStore
	}
	cfg, err := pgx.ParseConfig(bootstrapDSN)
	if err != nil {
		return nil, ErrStore
	}
	cfg.Host, cfg.Port, cfg.User, cfg.Database, cfg.Password = o.Address, o.Port, o.User, o.Database, ""
	cfg.TLSConfig, cfg.Fallbacks = o.TLS.Clone(), nil
	cfg.ValidateConnect, cfg.AfterConnect, cfg.AfterNetConnect = nil, nil, nil
	cfg.OAuthTokenProvider = nil
	cfg.ConnectTimeout = 5 * time.Second
	cfg.RuntimeParams = map[string]string{"application_name": "aprime-release-admission/v1", "statement_timeout": "10000", "lock_timeout": "3000", "TimeZone": "UTC", "search_path": "pg_catalog,pg_temp"}
	cfg.MaxProtocolMessageBodyLen = 4194304
	cfg.DefaultQueryExecMode = pgx.QueryExecModeExec
	return cfg, nil
}

// Close releases this connection without reconnecting/retrying any request.
func (s *Store) Close(ctx context.Context) error {
	if s == nil || s.conn == nil {
		return nil
	}
	return s.conn.Close(ctx)
}

// Transact executes the callback once in explicit READ COMMITTED. Cleanup uses
// its own bounded context; COMMIT loss yields no application receipt or resend.
func (s *Store) Transact(ctx context.Context, work func(app.Transaction) error) error {
	if s == nil || s.conn == nil || work == nil {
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
	if err = work(&transaction{tx, s.purpose}); err != nil {
		return err
	}
	if err = ctx.Err(); err != nil {
		return err
	}
	if tx.Commit(ctx) != nil {
		return ErrStore
	}
	return nil
}

// transaction implements the release admission ports on one PostgreSQL transaction. Its
// purpose selects the enrolled policy for the operation. Commit and rollback stay with
// the caller wrapping the complete admission or guard decision.
type transaction struct {
	tx      pgx.Tx
	purpose string
}

var _ app.Transaction = (*transaction)(nil)

// Now samples server wall time at each verifier boundary, not transaction start.
func (t *transaction) Now(ctx context.Context) (time.Time, error) {
	var now time.Time
	if t.tx.QueryRow(ctx, "SELECT clock_timestamp()").Scan(&now) != nil {
		return time.Time{}, ErrStore
	}
	return now.UTC(), nil
}
func (t *transaction) query(ctx context.Context, sql string, dst any, args ...any) error {
	var data []byte
	if t.tx.QueryRow(ctx, sql, args...).Scan(&data) != nil || len(data) > 4194304 || json.Unmarshal(data, dst) != nil {
		return ErrStore
	}
	return nil
}

// Policy loads the release admission policy for this transaction's enrolled purpose.
// Query or decoding failure returns an empty policy so the caller cannot proceed using
// partial pins.
func (t *transaction) Policy(ctx context.Context) (app.Policy, error) {
	var policy app.Policy
	if err := t.query(ctx, "SELECT pipeline_api.release_admission_policy($1::text)", &policy, t.purpose); err != nil {
		return app.Policy{}, err
	}
	return policy, nil
}

// document is an adapter-only transport of the complete SQL admission schema.
// Template bytes are hex for PostgreSQL; the application never sees driver JSON.
type document struct {
	app.Intent
	TemplateHex string `json:"template_hex"`
}

func encodeDocument(intent app.Intent) ([]byte, error) {
	return json.Marshal(document{intent, hex.EncodeToString(intent.Template)})
}

// encodePolicy normalizes time presentation so an equivalent offset cannot
// change the immutable provenance digest on a stable-ID retry.
func encodePolicy(pin app.Policy) ([]byte, error) {
	pin.Authority.NotBefore = pin.Authority.NotBefore.UTC()
	pin.Authority.NotAfter = pin.Authority.NotAfter.UTC()
	return json.Marshal(pin)
}
func (t *transaction) read(ctx context.Context, sql, id string) (app.Stored, error) {
	var wire struct {
		Document          document
		Expected          releaseauth.Expected
		Payload, Envelope []byte
		PayloadDigest     string
	}
	if err := t.query(ctx, sql, &wire, id); err != nil {
		return app.Stored{}, err
	}
	template, err := hex.DecodeString(wire.Document.TemplateHex)
	if err != nil || len(template) > 1048576 {
		return app.Stored{}, ErrStore
	}
	wire.Document.Template = template
	return app.Stored{Context: app.Context{Expected: wire.Expected, Intent: wire.Document.Intent}, Material: releaseauth.Material{Payload: wire.Payload, Envelope: wire.Envelope, PayloadDigest: wire.PayloadDigest}}, nil
}

// Read loads an authorization by its ID through the intake procedure. It returns the
// persisted release context for rechecking within this transaction.
func (t *transaction) Read(ctx context.Context, id string) (app.Stored, error) {
	return t.read(ctx, "SELECT pipeline_api.read_release_for_intake($1::uuid)", id)
}

// ReadGuard loads the stored release through the guard-specific database procedure. Guard
// decisions use this projection when binding the reviewed authorization to an attempt.
func (t *transaction) ReadGuard(ctx context.Context, id string) (app.Stored, error) {
	return t.read(ctx, "SELECT pipeline_api.read_release_for_guard($1::uuid)", id)
}

// Save records the contextual release, expected claims, original signed bytes and
// verification policy. It requires a verified proof and checks that the identifier
// returned by PostgreSQL matches the requested authorization.
func (t *transaction) Save(ctx context.Context, c app.Context, proof releaseauth.Verified, pin app.Policy) error {
	if !proof.Valid() {
		return ErrStore
	}
	doc, err := encodeDocument(c.Intent)
	if err != nil {
		return ErrStore
	}
	expected, err := json.Marshal(c.Expected)
	if err != nil {
		return ErrStore
	}
	policy, err := encodePolicy(pin)
	if err != nil {
		return ErrStore
	}
	m := proof.Material()
	var id string
	err = t.tx.QueryRow(ctx, "SELECT pipeline_api.record_contextual_release($1::jsonb,$2::jsonb,$3::bytea,$4::bytea,$5::text,$6::jsonb,$7::timestamptz)", string(doc), string(expected), m.Envelope, m.Payload, m.PayloadDigest, string(policy), proof.Claims().NotAfter).Scan(&id)
	if err != nil || id != c.Intent.AuthorizationID {
		return ErrStore
	}
	return nil
}

// Admit asks the intake procedure to admit the stored release at the expected head with
// the supplied policy. The returned identifier belongs to the database decision within
// the current transaction.
func (t *transaction) Admit(ctx context.Context, id string, head int64, pin app.Policy) (string, error) {
	policy, err := encodePolicy(pin)
	if err != nil {
		return "", ErrStore
	}
	var result string
	err = t.tx.QueryRow(ctx, "SELECT pipeline_api.admit_released_intent($1::uuid,$2::bigint,$3::jsonb)", id, head, string(policy)).Scan(&result)
	if err != nil {
		return "", ErrStore
	}
	return result, nil
}

// AdmitWorkload invokes the CR-specific gateway inside the verification transaction.
// The caller emits a receipt only after Transact confirms the commit.
func (t *transaction) AdmitWorkload(ctx context.Context, id string, head int64, pin app.Policy, origin app.WorkloadOrigin) (string, error) {
	policy, err := encodePolicy(pin)
	if err != nil {
		return "", ErrStore
	}
	observation, err := json.Marshal(origin)
	if err != nil {
		return "", ErrStore
	}
	var result string
	err = t.tx.QueryRow(ctx, "SELECT pipeline_api.admit_secureworkload($1::uuid,$2::bigint,$3::jsonb,$4::jsonb)",
		id, head, string(policy), string(observation)).Scan(&result)
	if err != nil {
		return "", ErrStore
	}
	return result, nil
}

// Allow records a guard decision for a particular attempt, observation and decision ID
// with the supplied reason, lifetime and policy. SQL errors return no decision
// identifier.
func (t *transaction) Allow(ctx context.Context, g app.GuardRequest, pin app.Policy) (string, error) {
	policy, err := encodePolicy(pin)
	if err != nil {
		return "", ErrStore
	}
	var result string
	err = t.tx.QueryRow(ctx, "SELECT pipeline_api.record_released_guard($1::uuid,$2::uuid,$3::uuid,$4::text,$5::integer,$6::jsonb)", g.AttemptID, g.ObservationID, g.DecisionID, g.Reason, g.TTLMillis, string(policy)).Scan(&result)
	if err != nil {
		return "", ErrStore
	}
	return result, nil
}

// callPrimary consumes one autocommit response on a fresh pinned connection.
// A lost response is never resent on behalf of a role.
func callPrimary(ctx context.Context, base *pgx.ConnConfig, dst any, application, sql string, args ...any) error {
	ctx, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()
	config := base.Copy()
	config.RuntimeParams["application_name"] = application
	conn, err := pgx.ConnectConfig(ctx, config)
	if err != nil {
		return ErrStore
	}
	defer conn.Close(ctx)
	var result []byte
	if conn.QueryRow(ctx, sql, args...).Scan(&result) != nil || json.Unmarshal(result, dst) != nil {
		return ErrStore
	}
	return nil
}
