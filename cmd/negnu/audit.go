package main

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/url"
	"os"
	"strings"
	"time"

	"github.com/jackc/pgx/v5"
	"pipeline-tool/internal/aprime/bootstrap/secureprofile"
)

var auditUnavailable = errors.New("NeGNU SHUE: audit unavailable; operation not confirmed")

// auditConnection opens a separate short-lived PostgreSQL connection from an
// operator-controlled URL file. Plain transport is permitted solely on loopback.
func auditConnection(ctx context.Context, path string) (*pgx.Conn, error) {
	raw, err := secureprofile.Read(path, 8192)
	if err != nil {
		return nil, auditUnavailable
	}
	dsn := strings.TrimSpace(string(raw))
	u, err := url.Parse(dsn)
	if err != nil || u.Scheme != "postgresql" || u.User == nil || u.Port() == "" || u.Path == "" || u.Hostname() == "" {
		return nil, auditUnavailable
	}
	q := u.Query()
	mode := q.Get("sslmode")
	ip := net.ParseIP(u.Hostname())
	if mode != "verify-full" && !(mode == "disable" && ip != nil && ip.IsLoopback()) {
		return nil, auditUnavailable
	}
	// Forbid service files, fallback hosts, and arbitrary libpq settings.
	for k := range q {
		if k != "sslmode" && k != "sslrootcert" && k != "sslcert" && k != "sslkey" {
			return nil, auditUnavailable
		}
	}
	cfg, err := pgx.ParseConfig(dsn)
	if err != nil || len(cfg.Fallbacks) != 0 || cfg.Host != u.Hostname() || cfg.Database != strings.TrimPrefix(u.Path, "/") {
		return nil, auditUnavailable
	}
	cfg.ConnectTimeout = 4 * time.Second
	conn, err := pgx.ConnectConfig(ctx, cfg)
	if err != nil {
		return nil, auditUnavailable
	}
	return conn, nil
}

// appendAudit writes one bounded event through the database's append function.
// Empty profiles preserve compatibility with deployments without audit enabled.
func appendAudit(ctx context.Context, profile, kind, subject string, payload any) (int64, error) {
	if profile == "" {
		return 0, nil
	}
	ctx, cancel := context.WithTimeout(ctx, 6*time.Second)
	defer cancel()
	data, err := json.Marshal(payload)
	if err != nil || len(data) > 1<<20 {
		return 0, auditUnavailable
	}
	conn, err := auditConnection(ctx, profile)
	if err != nil {
		return 0, err
	}
	defer conn.Close(ctx)
	var seq int64
	if conn.QueryRow(ctx, "SELECT negnu_audit.append($1,$2,$3::jsonb)", kind, subject, string(data)).Scan(&seq) != nil {
		return 0, auditUnavailable
	}
	return seq, nil
}

// auditCommand is a narrow CLI for a separate event producer and read-only
// consumers. It accepts structured events, never SQL from callers.
func auditCommand(ctx context.Context, args []string, out io.Writer) error {
	if len(args) == 2 && args[0] == "audit-query" {
		return queryAudit(ctx, args[1], os.Stdin, out)
	}
	if len(args) == 3 && args[0] == "audit-append" {
		var event struct {
			Kind, Subject string
			Payload       json.RawMessage
		}
		raw, err := secureprofile.Read(args[2], 1<<20)
		if err != nil || json.Unmarshal(raw, &event) != nil {
			return auditUnavailable
		}
		seq, err := appendAudit(ctx, args[1], event.Kind, event.Subject, event.Payload)
		if err != nil || seq == 0 {
			return auditUnavailable
		}
		_, err = fmt.Fprintln(out, seq)
		return err
	}
	if !(len(args) == 2 && (args[0] == "audit-history" || args[0] == "audit-check" || args[0] == "audit-export")) && !(len(args) == 3 && args[0] == "audit-check") {
		return auditUnavailable
	}
	ctx, cancel := context.WithTimeout(ctx, 15*time.Second)
	defer cancel()
	conn, err := auditConnection(ctx, args[1])
	if err != nil {
		return err
	}
	defer conn.Close(ctx)
	if args[0] == "audit-check" {
		return checkAudit(ctx, conn, args[2:], out)
	}
	query := "SELECT jsonb_build_object('seq',seq,'body',body,'hash',hash) FROM negnu_audit.events ORDER BY seq"
	if args[0] == "audit-history" {
		query = `SELECT jsonb_build_object('seq',seq,'body',body,'hash',hash)
			FROM negnu_audit.events WHERE (body->>'kind' IN ('panel_event','rollback_intent','action_error','action_requested')
			AND (body->'payload'->>'incident' IS NOT NULL OR body->'payload'->>'case' IN ('edit','sign','down') OR body->>'kind' = 'action_error'))
            OR (body->>'kind' = 'observation' AND body->'payload'->'status'->>'phase' IN ('Degraded','Progressing'))
            OR body->>'kind' IN ('status_failed','observer_error')
			ORDER BY seq DESC LIMIT 200`
	}
	rows, err := conn.Query(ctx, query)
	if err != nil {
		return auditUnavailable
	}
	defer rows.Close()
	for rows.Next() {
		var raw []byte
		if rows.Scan(&raw) != nil {
			return auditUnavailable
		}
		if _, err = fmt.Fprintln(out, string(raw)); err != nil {
			return err
		}
	}
	if rows.Err() != nil {
		return auditUnavailable
	}
	return nil
}

// checkAudit validates the entire chain and, if supplied, the historical
// head saved by the independent reader. Both reads use one database snapshot.
func checkAudit(ctx context.Context, conn *pgx.Conn, anchor []string, out io.Writer) error {
	tx, err := conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.RepeatableRead, AccessMode: pgx.ReadOnly})
	if err != nil {
		return auditUnavailable
	}
	defer tx.Rollback(ctx)
	var expected struct {
		Valid   bool
		Entries int64
		Head    string
	}
	if len(anchor) == 1 {
		raw, e := secureprofile.Read(anchor[0], 4096)
		if e != nil || json.Unmarshal(raw, &expected) != nil || !expected.Valid || expected.Entries < 0 || len(expected.Head) != 64 {
			return errors.New("NeGNU SHUE: invalid saved audit checkpoint")
		}
	}
	// Recompute locally; a DB administrator controls SQL functions and the head table.
	rows, e := tx.Query(ctx, "SELECT seq,body::text,hash FROM negnu_audit.events ORDER BY seq")
	if e != nil {
		return auditUnavailable
	}
	defer rows.Close()
	previous := strings.Repeat("0", 64)
	matches := expected.Entries == 0 && expected.Head == previous
	var count int64
	valid := true
	for rows.Next() {
		var seq int64
		var body, hash string
		var link struct {
			Seq      int64
			Previous string
		}
		if rows.Scan(&seq, &body, &hash) != nil {
			return auditUnavailable
		}
		count++
		actual := fmt.Sprintf("%x", sha256.Sum256([]byte(body)))
		if json.Unmarshal([]byte(body), &link) != nil || seq != count || link.Seq != seq || link.Previous != previous || actual != hash {
			valid = false
		}
		if seq == expected.Entries {
			matches = hash == expected.Head
		}
		previous = actual
	}
	if rows.Err() != nil {
		return auditUnavailable
	}
	var head string
	var entries int64
	if tx.QueryRow(ctx, "SELECT seq,hash FROM negnu_audit.head WHERE singleton").Scan(&entries, &head) != nil {
		return auditUnavailable
	}
	valid = valid && count == entries && head == previous
	result := map[string]any{"entries": count, "head": previous}
	if len(anchor) == 1 {
		result["checkpoint_valid"] = matches
		valid = valid && matches
	}
	result["valid"] = valid
	if tx.Commit(ctx) != nil {
		return auditUnavailable
	}
	if err := json.NewEncoder(out).Encode(result); err != nil {
		return err
	}
	if !valid {
		return errors.New("NeGNU SHUE: audit hash chain or checkpoint invalid")
	}
	return nil
}
