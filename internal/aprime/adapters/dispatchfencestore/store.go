// Package dispatchfencestore commits an external one-use fact immediately
// before a protected request. This primary never shares OperationStore state.
package dispatchfencestore

import (
	"context"
	"crypto/sha256"
	"crypto/tls"
	"encoding/hex"
	"encoding/json"
	"net"
	"os"
	"regexp"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	"pipeline-tool/internal/aprime/application/executor"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

var uuid = regexp.MustCompile(`^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$`)

const bootstrap = "host=127.0.0.1 port=1 user=unused dbname=unused password=unused servicefile=/dev/null passfile=/dev/null sslmode=disable sslcert='' sslkey='' sslrootcert='' sslpassword='' connect_timeout=5 target_session_attrs=any options='' application_name=aprime-dispatch-fence timezone=UTC min_protocol_version=3.0 max_protocol_version=3.0 channel_binding=disable require_auth=none sslnegotiation=postgres krbsrvname='' krbspn=''"

// Pin is independently provisioned alongside the proxy's private endpoint and
// mTLS identity. Neither a request file nor OperationStore can select it.
type Pin struct {
	AuthorityID, LineageID, ScopeID, WorkID string
	Epoch                                   int64
}

func (p Pin) valid() bool {
	return uuid.MatchString(p.AuthorityID) && uuid.MatchString(p.LineageID) &&
		reference(p.ScopeID) && uuid.MatchString(p.WorkID) && p.Epoch > 0
}

// Work is an enrollment input for the trusted authority operator. The stable
// request key is independent of the mutable Plan/Attempt and its exact command
// digest binds every field and the original HTTP body. Description grants no use.
type Work struct {
	StoreID, DomainID, ScopeID, Principal, RequestID, CommandDigest string
}

// Describe derives the identity and exact command digest from the independently
// retained request. The operator still authenticates admission before enrollment.
func Describe(command executor.Command) (Work, error) {
	intent := command.Context.Intent
	scope := command.Key.Scope
	if !intake.ConsistentContext(command.Context) || command.Kind != "create" ||
		command.Context.Expected.CanonicalizationVersion != executor.TemplateBytesV2 ||
		!uuid.MatchString(command.Key.Store.UUID) || !reference(scope.CoordinationID) ||
		scope.ControlDomainID == "" || len(scope.ControlDomainID) > 256 ||
		intent.Principal == "" || len(intent.Principal) > 512 ||
		intent.RequestKey == "" || len(intent.RequestKey) > 512 ||
		len(intent.Template) == 0 || len(intent.Template) > 1<<20 ||
		digest(intent.Template) != intent.SpecDigest {
		return Work{}, executor.ErrDispatchFence
	}
	exact, err := json.Marshal(struct {
		Version, BodyDigest string
		Command             executor.Command
	}{"aprime-dispatch-work/v1", intent.SpecDigest, command})
	if err != nil {
		return Work{}, executor.ErrDispatchFence
	}
	return Work{StoreID: command.Key.Store.UUID, DomainID: scope.ControlDomainID, ScopeID: scope.CoordinationID,
		Principal: intent.Principal, RequestID: intent.RequestKey, CommandDigest: digest(exact)}, nil
}

func reference(value string) bool {
	return value != "" && len(value) <= 256 && strings.TrimSpace(value) == value && !strings.ContainsAny(value, "\x00\r\n\t")
}

func digest(data []byte) string {
	sum := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(sum[:])
}

// ConnectionOptions selects one numeric PostgreSQL endpoint, database, login and TLS
// identity. The fence, journal anchor and continuity registry each receive their own
// enrolled connection settings at the composition boundary.
type ConnectionOptions struct {
	Address        string
	Port           uint16
	Database, User string
	TLS            *tls.Config
}

// AnchorOptions binds a dispatch scope to the independently administered journal anchor
// identified by ID. A restore-enabled enrollment adds Continuity so the proxy can check
// the registry and the anchor database incarnation.
type AnchorOptions struct {
	ConnectionOptions
	ID         string
	Continuity *ContinuityOptions
}

// ContinuityOptions fixes the independently enrolled v3 recovery gate and the
// expected physical database incarnation of the anchor.
type ContinuityOptions struct {
	ConnectionOptions
	Incarnation, Instance string
}

// Options binds the journal primary and exactly one pinned use. An Anchor
// selects the explicit anchored protocol for every burn from this Store.
type Options struct {
	ConnectionOptions
	Pin    Pin
	Anchor *AnchorOptions
}

// Store is a bounded one-use port. It opens fresh sessions and has
// no authority to enroll work, reset history, reopen a scope or retry COMMIT.
type Store struct {
	config, anchor, continuity      *pgx.ConnConfig
	pin                             Pin
	anchorID, incarnation, instance string
}

var _ executor.DispatchFence = (*Store)(nil)

// New validates explicit isolated TLS configuration without opening a socket.
func New(o Options) (*Store, error) {
	for _, entry := range os.Environ() {
		k, value, _ := strings.Cut(entry, "=")
		if strings.HasPrefix(k, "PG") && value != "" {
			return nil, executor.ErrDispatchFence
		}
	}
	if !o.Pin.valid() {
		return nil, executor.ErrDispatchFence
	}
	cfg, err := configuration(o.ConnectionOptions, "aprime-dispatch-fence/v1")
	if err != nil {
		return nil, err
	}
	s := &Store{config: cfg, pin: o.Pin}
	if o.Anchor != nil {
		if !uuid.MatchString(o.Anchor.ID) || (o.Port == o.Anchor.Port && net.ParseIP(o.Address).Equal(net.ParseIP(o.Anchor.Address))) {
			return nil, executor.ErrDispatchJournal
		}
		s.anchor, err = configuration(o.Anchor.ConnectionOptions, "aprime-dispatch-anchor/v1")
		if err != nil {
			return nil, executor.ErrDispatchJournal
		}
		s.anchorID = o.Anchor.ID
		if c := o.Anchor.Continuity; c != nil {
			if !uuid.MatchString(c.Incarnation) || !anchorInstance.MatchString(c.Instance) {
				return nil, executor.ErrDispatchRecovery
			}
			s.continuity, err = configuration(c.ConnectionOptions, "aprime-dispatch-continuity/v1")
			if err != nil {
				return nil, executor.ErrDispatchRecovery
			}
			s.continuity.RuntimeParams["idle_in_transaction_session_timeout"] = "35000"
			s.incarnation, s.instance = c.Incarnation, c.Instance
		}
	}
	return s, nil
}

func configuration(o ConnectionOptions, application string) (*pgx.ConnConfig, error) {
	if net.ParseIP(o.Address) == nil || o.Port == 0 || o.Database == "" || o.User == "" ||
		strings.ContainsAny(o.User+o.Database, "\x00\r\n") || o.TLS == nil || o.TLS.InsecureSkipVerify ||
		o.TLS.RootCAs == nil || o.TLS.VerifyConnection == nil || o.TLS.ServerName == "" || len(o.TLS.Certificates) != 1 {
		return nil, executor.ErrDispatchFence
	}
	cfg, err := pgx.ParseConfig(bootstrap)
	if err != nil {
		return nil, executor.ErrDispatchFence
	}
	cfg.Host, cfg.Port, cfg.User, cfg.Database, cfg.Password = o.Address, o.Port, o.User, o.Database, ""
	cfg.TLSConfig, cfg.Fallbacks = o.TLS.Clone(), nil
	cfg.ValidateConnect, cfg.AfterConnect, cfg.AfterNetConnect = nil, nil, nil
	cfg.OAuthTokenProvider = nil
	cfg.ConnectTimeout = 5 * time.Second
	cfg.DefaultQueryExecMode = pgx.QueryExecModeExec
	cfg.MaxProtocolMessageBodyLen = 65536
	cfg.RuntimeParams = map[string]string{"application_name": application, "search_path": "pg_catalog,pg_temp",
		"statement_timeout": "5000", "lock_timeout": "2500", "synchronous_commit": "on"}
	return cfg, nil
}

func closeConnection(conn *pgx.Conn) {
	cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	_ = conn.Close(cleanup)
}

// Burn verifies a legacy fence receipt and, for v2, confirms the separate
// anchor while holding the source scope lock. V3 requires Hold first.
func (s *Store) Burn(ctx context.Context, expected executor.Expected) error {
	if s == nil || s.config == nil {
		return executor.ErrDispatchFence
	}
	if s.continuity != nil {
		return executor.ErrDispatchRecovery
	}
	return s.burn(ctx, expected)
}

func (s *Store) burn(ctx context.Context, expected executor.Expected) error {
	if ctx.Err() != nil || !uuid.MatchString(expected.Marker.MarkerID) || !reference(expected.InvocationID) {
		return executor.ErrDispatchFence
	}
	work, err := Describe(expected.Command)
	if err != nil || work.ScopeID != s.pin.ScopeID {
		return executor.ErrDispatchFence
	}
	conn, err := pgx.ConnectConfig(ctx, s.config.Copy())
	if err != nil {
		return executor.ErrDispatchFence
	}
	defer closeConnection(conn)
	tx, err := conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted, AccessMode: pgx.ReadWrite})
	if err != nil {
		return executor.ErrDispatchFence
	}
	// Closing the one-shot session rolls back any uncommitted transaction.
	var got Pin
	var marker, invocation, command, permit string
	var sequence int64
	p := s.pin
	const parameters = `($1::uuid,$2::uuid,$3::text,$4::bigint,$5::uuid,$6::uuid,
		$7::text,$8::text,$9::text,$10::text,$11::uuid,$12::text`
	query := `SELECT authority_id::text, lineage_id::text, scope_id::text, work_id::text, epoch,
		marker_id::text, invocation_id::text, command_digest, permit_id::text, sequence
		FROM dispatch_fence_api.burn` + parameters + ")"
	fields := []any{&got.AuthorityID, &got.LineageID, &got.ScopeID, &got.WorkID, &got.Epoch,
		&marker, &invocation, &command, &permit, &sequence}
	args := []any{p.AuthorityID, p.LineageID, p.ScopeID, p.Epoch, p.WorkID,
		work.StoreID, work.DomainID, work.Principal, work.RequestID, work.CommandDigest,
		expected.Marker.MarkerID, expected.InvocationID}
	var before, after string
	if s.anchor != nil {
		function := "burn_anchored"
		if s.continuity != nil {
			function = "burn_recoverable"
		}
		query = `SELECT (receipt).authority_id::text, (receipt).lineage_id::text, (receipt).scope_id::text,
			(receipt).work_id::text, (receipt).epoch, (receipt).marker_id::text, (receipt).invocation_id::text,
			(receipt).command_digest, (receipt).permit_id::text, (receipt).sequence, before_digest, after_digest
			FROM dispatch_fence_api.` + function + parameters + ",$13::uuid)"
		args = append(args, s.anchorID)
		fields = append(fields, &before, &after)
	}
	err = tx.QueryRow(ctx, query, args...).Scan(fields...)
	if err != nil || got != p || marker != expected.Marker.MarkerID || invocation != expected.InvocationID ||
		command != work.CommandDigest || !uuid.MatchString(permit) || sequence < 1 || ctx.Err() != nil {
		return executor.ErrDispatchFence
	}
	if s.anchor != nil {
		if err := s.advanceAnchor(ctx, before, after); err != nil {
			return err
		}
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return executor.ErrDispatchFence
	}
	return nil
}
