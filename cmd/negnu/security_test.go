package main

import (
	"bytes"
	"context"
	"crypto/x509"
	"path/filepath"
	"testing"
)

// TestTransportReasons protects the distinction between TLS trust failures,
// availability errors and normal responses without logging raw error strings.
func TestTransportReasons(t *testing.T) {
	for _, c := range []struct {
		err  error
		code int
		want string
	}{
		{x509.HostnameError{}, 0, "tls_name"},
		{x509.UnknownAuthorityError{}, 0, "tls_ca"},
		{x509.CertificateInvalidError{Reason: x509.Expired}, 0, "tls_validity"},
		{context.DeadlineExceeded, 0, "timeout"},
		{nil, 429, "http_429"}, {nil, 503, "http_503"}, {nil, 200, ""},
	} {
		if got := transportReason(c.err, c.code); got != c.want {
			t.Errorf("%s, want %s", got, c.want)
		}
	}
}

// TestEvidenceRequiresConfiguredAudit checks that an operator requesting
// durable logging receives the audit error even for an invalid input.
func TestEvidenceRequiresConfiguredAudit(t *testing.T) {
	var out, diagnostic bytes.Buffer
	dir := t.TempDir()
	profile := filepath.Join(dir, "missing")
	code := run(t.Context(), []string{"verify", profile, profile, "uid", "1", "--audit", profile}, &out, &diagnostic)
	if code != 1 || out.Len() != 0 || !bytes.Contains(diagnostic.Bytes(), []byte("audit unavailable")) {
		t.Fatalf("missing audit must fail without output, got %d %q", code, diagnostic.String())
	}
}
