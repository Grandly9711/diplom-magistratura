// Package floorstore accesses only the independently enrolled floor authority
// through explicit mTLS and primary READ COMMITTED gateways. It has no operation-
// store, KMS, Kubernetes or enrollment/reset capability.
package floorstore

import (
	"context"
	"crypto/tls"
	"net"
	"os"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
)

const bootstrapDSN = "host=127.0.0.1 port=1 user=unused dbname=unused password=unused servicefile=/dev/null passfile=/dev/null sslmode=disable sslcert='' sslkey='' sslrootcert='' sslpassword='' connect_timeout=5 target_session_attrs=any options='' application_name=aprime-independent-floor timezone=UTC min_protocol_version=3.0 max_protocol_version=3.0 channel_binding=disable require_auth=none sslnegotiation=postgres krbsrvname='' krbspn=''"

// Options pins an operator-supplied IP/port/database/LOGIN. There is no DSN,
// password, environment credential, service file, DNS failover or plaintext path.
type Options struct {
	Address        string
	Port           uint16
	Database, User string
	TLS            *tls.Config
	Recovery       bool
}

// Store owns one independent-authority connection for a one-shot process.
// Database LOGIN/OID/enrollment and separate writer/recovery grants authorize use.
type Store struct {
	conn     *pgx.Conn
	codec    fence.Codec
	pin      fence.Pin
	recovery bool
}

// Connect checks explicit TLS authority before opening the socket. The caller
// supplies a deadline and closes the connection; errors disclose no credentials.
func Connect(ctx context.Context, o Options, codec fence.Codec, pin fence.Pin) (*Store, error) {
	if codec == nil {
		return nil, fence.ErrFence
	}
	cfg, err := configuration(o)
	if err != nil {
		return nil, err
	}
	conn, err := pgx.ConnectConfig(ctx, cfg)
	if err != nil {
		return nil, fence.ErrFence
	}
	return &Store{conn: conn, codec: codec, pin: pin, recovery: o.Recovery}, nil
}
func configuration(o Options) (*pgx.ConnConfig, error) {
	// pgx's parser also reads libpq environment/service files. Reject that
	// configuration channel before invoking it; these one-shot processes require
	// an environment without PG* settings, rather than silently merging authority.
	for _, entry := range os.Environ() {
		key, value, _ := strings.Cut(entry, "=")
		if strings.HasPrefix(key, "PG") && value != "" {
			return nil, fence.ErrFence
		}
	}

	if net.ParseIP(o.Address) == nil || o.Port == 0 || o.User == "" || o.Database == "" || strings.ContainsAny(o.User+o.Database, "\x00\r\n") || o.TLS == nil || o.TLS.InsecureSkipVerify || o.TLS.VerifyConnection == nil || o.TLS.RootCAs == nil || o.TLS.ServerName == "" || len(o.TLS.Certificates) == 0 {
		return nil, fence.ErrFence
	}
	// pgx requires its parser-created private flag. Every supported filesystem,
	// endpoint and credential input is overridden BEFORE ParseConfig; replace
	// runtime settings, TLS and callbacks afterward. PG* variables have already been refused; no ambient file is opened.
	cfg, err := pgx.ParseConfig(bootstrapDSN)
	if err != nil {
		return nil, fence.ErrFence
	}
	cfg.Host, cfg.Port, cfg.User, cfg.Database, cfg.Password = o.Address, o.Port, o.User, o.Database, ""
	cfg.TLSConfig, cfg.Fallbacks = o.TLS.Clone(), nil
	cfg.ValidateConnect, cfg.AfterConnect, cfg.AfterNetConnect = nil, nil, nil
	cfg.OAuthTokenProvider = nil
	cfg.ConnectTimeout = 5 * time.Second
	cfg.RuntimeParams = map[string]string{"application_name": "aprime-independent-floor/v1", "statement_timeout": "10000", "lock_timeout": "3000", "TimeZone": "UTC", "search_path": "pg_catalog,pg_temp"}
	// Head responses are bounded separately; there is no operation-store query.
	cfg.MaxProtocolMessageBodyLen = 1 << 20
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
