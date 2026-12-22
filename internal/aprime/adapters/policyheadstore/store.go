// Package policyheadstore reads the independent approved-capsule primary with
// explicit mTLS. It has no publish/enroll/reset, OperationStore or Kubernetes API.
package policyheadstore

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"net"
	"os"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	policy "pipeline-tool/internal/aprime/adapters/executorpolicyfile"
	"pipeline-tool/internal/aprime/application/executor"
)

// Options selects the numeric endpoint, database login and TLS identity used to read a
// policy head. Clock supplies time for credential checks. The expected policy identity
// and minimum revision are supplied independently when connecting.
type Options struct {
	Address        string
	Port           uint16
	Database, User string
	TLS            *tls.Config
	Clock          executor.Clock
}

// Store owns one scoped read-only authority connection, separate from the
// OperationStore connection/credentials/storage. Only confirmed reads return data.
type Store struct {
	conn   *pgx.Conn
	pin    policy.HeadPin
	clock  executor.Clock
	client []*x509.Certificate
	chains [][]*x509.Certificate
}

const safeDSN = "host=127.0.0.1 port=1 user=unused dbname=unused password=unused servicefile=/dev/null passfile=/dev/null sslmode=disable sslcert='' sslkey='' sslrootcert='' sslpassword='' connect_timeout=5 target_session_attrs=any options='' application_name=aprime-policy-head timezone=UTC min_protocol_version=3.0 max_protocol_version=3.0 channel_binding=disable require_auth=none sslnegotiation=postgres krbsrvname='' krbspn=''"

// Connect never reads a caller DSN, password, service file or fallback endpoint.
func Connect(ctx context.Context, o Options, pin policy.HeadPin) (*Store, error) {
	for _, entry := range os.Environ() {
		key, value, _ := strings.Cut(entry, "=")
		if strings.HasPrefix(key, "PG") && value != "" {
			return nil, policy.ErrSource
		}
	}
	if net.ParseIP(o.Address) == nil || o.Port == 0 || o.Database == "" || o.User == "" || strings.ContainsAny(o.User+o.Database, "\x00\r\n") || o.TLS == nil || o.TLS.InsecureSkipVerify || o.TLS.VerifyConnection == nil || o.TLS.RootCAs == nil || o.TLS.ServerName == "" || len(o.TLS.Certificates) != 1 || o.Clock == nil || !policy.ValidHeadPin(pin) {
		return nil, policy.ErrSource
	}
	cfg, err := pgx.ParseConfig(safeDSN)
	if err != nil {
		return nil, policy.ErrSource
	}
	cfg.Host, cfg.Port, cfg.User, cfg.Database, cfg.Password = o.Address, o.Port, o.User, o.Database, ""
	cfg.TLSConfig, cfg.Fallbacks = o.TLS.Clone(), nil
	cfg.ValidateConnect, cfg.AfterConnect, cfg.AfterNetConnect = nil, nil, nil
	cfg.OAuthTokenProvider = nil
	cfg.ConnectTimeout = 5 * time.Second
	cfg.DefaultQueryExecMode = pgx.QueryExecModeExec
	cfg.MaxProtocolMessageBodyLen = 1 << 20
	cfg.RuntimeParams = map[string]string{"application_name": "aprime-policy-head/v1", "statement_timeout": "10000", "lock_timeout": "3000", "TimeZone": "UTC", "search_path": "pg_catalog,pg_temp"}
	conn, err := pgx.ConnectConfig(ctx, cfg)
	if err != nil {
		return nil, policy.ErrSource
	}
	closeFailure := func() (*Store, error) {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = conn.Close(c)
		return nil, policy.ErrSource
	}
	channel, ok := conn.PgConn().Conn().(interface{ ConnectionState() tls.ConnectionState })
	if !ok {
		return closeFailure()
	}
	var client []*x509.Certificate
	for _, der := range o.TLS.Certificates[0].Certificate {
		certificate, err := x509.ParseCertificate(der)
		if err != nil {
			return closeFailure()
		}
		client = append(client, certificate)
	}
	s := &Store{conn: conn, pin: pin, clock: o.Clock, client: client, chains: channel.ConnectionState().VerifiedChains}
	if !s.currentCertificates(ctx) {
		return closeFailure()
	}
	return s, nil
}

// Current starts a new primary RC read for every use and withholds its result
// on COMMIT/cancellation uncertainty. SQL rechecks actual LOGIN/OID/enrollment.
func (s *Store) Current(ctx context.Context) (policy.CurrentHead, error) {
	if s == nil || s.conn == nil || !s.currentCertificates(ctx) {
		return policy.CurrentHead{}, policy.ErrSource
	}
	tx, err := s.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted, AccessMode: pgx.ReadOnly})
	if err != nil {
		return policy.CurrentHead{}, policy.ErrSource
	}
	defer func() {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(c)
	}()
	p := s.pin
	var h policy.CurrentHead
	if tx.QueryRow(ctx, "SELECT * FROM policy_head_api.current_head($1::uuid,$2::uuid,$3::uuid,$4::text)", p.ServiceID, p.IncarnationID, p.EnrollmentID, p.PolicyID).Scan(&h.ServiceID, &h.IncarnationID, &h.EnrollmentID, &h.PolicyID, &h.Revision, &h.Digest, &h.Active) != nil || ctx.Err() != nil {
		return policy.CurrentHead{}, policy.ErrSource
	}
	if err = tx.Commit(ctx); err != nil || ctx.Err() != nil || !s.currentCertificates(ctx) {
		return policy.CurrentHead{}, policy.ErrSource
	}
	return h, nil
}

// Close releases this process's management connection without retrying a query.
func (s *Store) Close(ctx context.Context) error {
	if s == nil || s.conn == nil {
		return nil
	}
	return s.conn.Close(ctx)
}

// currentCertificates rechecks the actual loaded client path and at least one
// complete authenticated server path at every read, including after COMMIT.
// A persistent TLS channel cannot extend an expired credential or CA's lifetime.
func (s *Store) currentCertificates(ctx context.Context) bool {
	if s == nil || s.clock == nil || len(s.client) == 0 {
		return false
	}
	now, err := s.clock.Now(ctx)
	if err != nil || now.IsZero() {
		return false
	}
	current := func(path []*x509.Certificate) bool {
		if len(path) == 0 {
			return false
		}
		for _, certificate := range path {
			if certificate == nil || now.Before(certificate.NotBefore) || now.After(certificate.NotAfter) {
				return false
			}
		}
		return true
	}
	if !current(s.client) {
		return false
	}
	for _, chain := range s.chains {
		if current(chain) {
			return ctx.Err() == nil
		}
	}
	return false
}
