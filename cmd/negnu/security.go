package main

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"strconv"
	"time"
)

// auditTransport reports only bounded classifications. Request URLs, headers,
// credentials and provider error strings are deliberately excluded.
type auditTransport struct {
	next                    http.RoundTripper
	profile, subject, trace string
}

func transportReason(err error, code int) string {
	if err == nil {
		if code >= 300 {
			return "http_" + strconv.Itoa(code)
		}
		return ""
	}
	var pin interface{ ServerSPKIMismatch() }
	var name x509.HostnameError
	var authority x509.UnknownAuthorityError
	var invalid x509.CertificateInvalidError
	var certificate *tls.CertificateVerificationError
	var network net.Error
	switch {
	case errors.As(err, &pin):
		return "tls_spki"
	case errors.As(err, &name):
		return "tls_name"
	case errors.As(err, &authority):
		return "tls_ca"
	case errors.As(err, &invalid) && invalid.Reason == x509.Expired:
		return "tls_validity"
	case errors.As(err, &certificate):
		return "tls_certificate"
	case errors.Is(err, context.DeadlineExceeded) || errors.As(err, &network) && network.Timeout():
		return "timeout"
	default:
		return "connection_failed"
	}
}

func (a auditTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	started := time.Now()
	response, err := a.next.RoundTrip(req)
	code := 0
	if response != nil {
		code = response.StatusCode
	}
	if reason := transportReason(err, code); reason != "" {
		p := map[string]any{"trace": a.trace, "reason": reason, "method": req.Method, "status_code": code, "elapsed_ms": time.Since(started).Milliseconds()}
		if _, e := appendAudit(req.Context(), a.profile, "transport_event", a.subject, p); e != nil {
			if response != nil {
				response.Body.Close()
			}
			return nil, e
		}
	}
	return response, err
}

// queryAudit reads a bounded page from the entire journal. Filters are SQL
// parameters and the stable seq cursor is independent of concurrent appends.
func queryAudit(ctx context.Context, profile string, input io.Reader, out io.Writer) error {
	var f struct {
		Severity, Trace, Search, Actor string
		Before                         int64
	}
	dec := json.NewDecoder(io.LimitReader(input, 4096))
	dec.DisallowUnknownFields()
	if dec.Decode(&f) != nil || dec.Decode(new(any)) != io.EOF || len(f.Search) > 256 || len(f.Trace) > 160 || len(f.Actor) > 64 || f.Before < 0 {
		return auditUnavailable
	}
	switch f.Severity {
	case "", "info", "warning", "high", "critical":
	default:
		return auditUnavailable
	}
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	conn, err := auditConnection(ctx, profile)
	if err != nil {
		return err
	}
	defer conn.Close(ctx)
	rows, err := conn.Query(ctx, `SELECT jsonb_build_object('seq',seq,'body',body,'hash',hash,'severity',severity,'trace',trace)
        FROM negnu_audit.security_events
        WHERE ($1::text='' OR severity=$1) AND ($2::text='' OR trace=$2)
          AND ($3::bigint=0 OR seq<$3) AND ($4::text='' OR body->>'actor'=$4)
          AND ($5::text='' OR strpos(lower(body::text),lower($5))>0
               OR strpos(lower(trace),lower($5))>0 OR seq::text=$5)
        ORDER BY seq DESC LIMIT 26`, f.Severity, f.Trace, f.Before, f.Actor, f.Search)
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
