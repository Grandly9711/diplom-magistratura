// Package observationstore exposes only the collection/check SQL gateways on
// one explicit mTLS connection. It never retries an ambiguous submission.
package observationstore

import (
	"context"
	"crypto/rand"
	"crypto/tls"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net"
	"os"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	obs "pipeline-tool/internal/aprime/application/observation"
)

const bootstrapDSN = "host=127.0.0.1 port=1 user=unused dbname=unused password=unused servicefile=/dev/null passfile=/dev/null sslmode=disable sslcert='' sslkey='' sslrootcert='' sslpassword='' connect_timeout=5 target_session_attrs=any options='' application_name=aprime-observation timezone=UTC min_protocol_version=3.0 max_protocol_version=3.0 channel_binding=disable require_auth=none sslnegotiation=postgres krbsrvname='' krbspn=''"

var ErrStore = errors.New("observation store unavailable or request refused")

// Options pins an operator-supplied IP/port/database/LOGIN. There is no DSN,
// password, environment credential, service file, DNS failover or plaintext path.
type Options struct {
	Address        string
	Port           uint16
	Database, User string
	TLS            *tls.Config
}

// Store owns one connection for a one-shot process. Database authorization
// separates Witness and Controller even though the adapter implements both ports.
type Store struct{ conn *pgx.Conn }

// Connect checks explicit TLS authority before opening the socket. The caller
// supplies a deadline and closes the connection; errors disclose no credentials.
func Connect(ctx context.Context, o Options) (*Store, error) {
	cfg, err := configuration(o)
	if err != nil {
		return nil, err
	}
	conn, err := pgx.ConnectConfig(ctx, cfg)
	if err != nil {
		return nil, ErrStore
	}
	return &Store{conn}, nil
}
func configuration(o Options) (*pgx.ConnConfig, error) {
	// pgx's parser also reads libpq environment/service files. Reject that
	// configuration channel before invoking it; these one-shot processes require
	// an environment without PG* settings, rather than silently merging authority.
	for _, entry := range os.Environ() {
		key, value, _ := strings.Cut(entry, "=")
		if strings.HasPrefix(key, "PG") && value != "" {
			return nil, ErrStore
		}
	}

	if net.ParseIP(o.Address) == nil || o.Port == 0 || o.User == "" || o.Database == "" || strings.ContainsAny(o.User+o.Database, "\x00\r\n") || o.TLS == nil || o.TLS.InsecureSkipVerify || o.TLS.VerifyConnection == nil || o.TLS.RootCAs == nil || o.TLS.ServerName == "" || len(o.TLS.Certificates) == 0 {
		return nil, ErrStore
	}
	// pgx requires its parser-created private flag. Every supported filesystem,
	// endpoint and credential input is overridden BEFORE ParseConfig; replace
	// runtime settings, TLS and callbacks afterward. PG* variables have already been refused; no ambient file is opened.
	cfg, err := pgx.ParseConfig(bootstrapDSN)
	if err != nil {
		return nil, ErrStore
	}
	cfg.Host, cfg.Port, cfg.User, cfg.Database, cfg.Password = o.Address, o.Port, o.User, o.Database, ""
	cfg.TLSConfig, cfg.Fallbacks = o.TLS.Clone(), nil
	cfg.ValidateConnect, cfg.AfterConnect, cfg.AfterNetConnect = nil, nil, nil
	cfg.OAuthTokenProvider = nil
	cfg.ConnectTimeout = 5 * time.Second
	cfg.RuntimeParams = map[string]string{"application_name": "aprime-observation/v1", "statement_timeout": "10000", "lock_timeout": "3000", "TimeZone": "UTC", "search_path": "pg_catalog,pg_temp"}
	cfg.MaxProtocolMessageBodyLen = 1048576
	cfg.DefaultQueryExecMode = pgx.QueryExecModeExec
	return cfg, nil
}

// Close releases this process's connection; it does not retry failed writes.
func (s *Store) Close(ctx context.Context) error {
	if s == nil || s.conn == nil {
		return nil
	}
	return s.conn.Close(ctx)
}
func (s *Store) query(ctx context.Context, statement string, dst any, args ...any) error {
	if s == nil || s.conn == nil {
		return ErrStore
	}
	var data []byte
	if s.conn.QueryRow(ctx, statement, args...).Scan(&data) != nil || len(data) > 1048576 || json.Unmarshal(data, dst) != nil {
		return ErrStore
	}
	return nil
}

// Load returns current DB time and exact static identity to the Witness. The
// owner gateway authenticates SESSION_USER/OID/scope/key before publishing it.
func (s *Store) Load(ctx context.Context, request, key string) (obs.Context, error) {
	var info obs.Context
	err := s.query(ctx, "SELECT pipeline_api.load_observation_context($1::uuid,$2::uuid)", &info, request, key)
	normalize(&info)
	return info, err
}

// Submit atomically stores the frozen byte pair through SQL admission. A lost
// reply is returned as an error; a caller must inspect the request, never resend
// an Effect or silently manufacture a second proof.
func (s *Store) Submit(ctx context.Context, signed obs.Signed) (obs.Receipt, error) {
	vid, err := uuid()
	if err != nil {
		return obs.Receipt{}, err
	}
	eid, err := uuid()
	if err != nil {
		return obs.Receipt{}, err
	}
	m := signed.Message
	q, n := m.Challenge, m.Snapshot
	var receipt obs.Receipt
	err = s.query(ctx, `SELECT pipeline_api.submit_signed_observation($1::uuid,$2::uuid,$3::uuid,$4::uuid,$5::text,$6::text,$7::text,$8::text,$9::text,$10::timestamptz,$11::bytea,$12::bytea,$13::text)`, &receipt, q.RequestID, m.KeyID, vid, eid, q.Nonce, n.Presence, n.UID, n.ResourceVersion, n.ResponseDigest, n.ObservedAt, signed.Payload, signed.Envelope, signed.SignatureDigest)
	receipt.ReceivedAt = receipt.ReceivedAt.UTC()
	return receipt, err
}

// Read loads the exact saved bytes for the separate Controller verifier. A
// database signature result is intentionally not part of this projection.
func (s *Store) Read(ctx context.Context, verification string) (obs.Stored, error) {
	var wire struct {
		Context                                               obs.Context
		Payload, Envelope                                     []byte
		PayloadDigest, SignatureDigest                        string
		Receipt                                               obs.Receipt
		Verdict, Presence, UID, ResourceVersion, ActualDigest string
	}
	if err := s.query(ctx, "SELECT pipeline_api.read_signed_observation($1::uuid)", &wire, verification); err != nil {
		return obs.Stored{}, err
	}
	normalize(&wire.Context)
	wire.Receipt.ReceivedAt = wire.Receipt.ReceivedAt.UTC()
	return obs.Stored{Context: wire.Context, Signed: obs.Signed{Payload: wire.Payload, Envelope: wire.Envelope, PayloadDigest: wire.PayloadDigest, SignatureDigest: wire.SignatureDigest}, Receipt: wire.Receipt, Verdict: wire.Verdict, Presence: wire.Presence, UID: wire.UID, ResourceVersion: wire.ResourceVersion, ActualDigest: wire.ActualDigest}, nil
}

// Record publishes only the application's cryptographic decision for this exact
// payload/key/bundle. SQL still checks current key/trust; this call cannot finalize.
func (s *Store) Record(ctx context.Context, saved obs.Stored, trust obs.Trust, status, reason string) error {
	if s == nil || s.conn == nil || (status != "valid" && status != "invalid" && status != "unverifiable") {
		return ErrStore
	}
	var why any = reason
	if reason == "" {
		why = nil
	}
	_, err := s.conn.Exec(ctx, `SELECT pipeline_api.record_evidence_signature_check($1::uuid,'ed25519/dsse-v1','aprime-observation/v1',$2::text,$3::text,$4::text,$5::text,'aprime-observation/v1',$6::text)`, saved.Receipt.VerificationID, saved.Signed.PayloadDigest, trust.KeyDigest, status, why, trust.BundleDigest)
	if err != nil {
		return ErrStore
	}
	return nil
}
func normalize(c *obs.Context) {
	c.DatabaseNow = c.DatabaseNow.UTC()
	c.Challenge.IssuedAt = c.Challenge.IssuedAt.UTC()
	c.Challenge.ExpiresAt = c.Challenge.ExpiresAt.UTC()
}
func uuid() (string, error) {
	var b [16]byte
	if _, err := rand.Read(b[:]); err != nil {
		return "", ErrStore
	}
	b[6] = b[6]&15 | 64
	b[8] = b[8]&63 | 128
	v := hex.EncodeToString(b[:])
	return v[:8] + "-" + v[8:12] + "-" + v[12:16] + "-" + v[16:20] + "-" + v[20:], nil
}
