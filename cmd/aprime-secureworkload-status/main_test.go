package main

import (
	"bytes"
	"crypto/x509"
	"encoding/pem"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/bootstrap/secureprofile"
)

func TestCommandRefusesInvalidInput(t *testing.T) {
	path := filepath.Join(t.TempDir(), "profile.json")
	for _, json := range []string{
		`{"Version":"aprime-secureworkload-status/v1","Kubeconfig":"ambient"}`,
		`{"Version":"v0","Version":"aprime-secureworkload-status/v1"}`,
		`{"version":"aprime-secureworkload-status/v1"}`,
		strings.Repeat(" ", (16<<10)+1),
	} {
		if err := os.WriteFile(path, []byte(json), 0600); err != nil {
			t.Fatal(err)
		}
		if _, err := readProfile(path); !errors.Is(err, errProfile) {
			t.Fatalf("ambiguous or oversized profile accepted: %v", err)
		}
	}
	var out, stderr bytes.Buffer
	if code := run([]string{"run-once", path}, &out, &stderr); code != 2 || out.Len() != 0 || stderr.Len() == 0 {
		t.Fatalf("usage exit=%d, stdout=%q, stderr=%q", code, &out, &stderr)
	}
	stderr.Reset()
	if code := run([]string{"run-once", path, t.TempDir()}, &out, &stderr); code != 1 || out.Len() != 0 || stderr.Len() == 0 {
		t.Fatalf("profile exit=%d, stdout=%q, stderr=%q", code, &out, &stderr)
	}
}

func TestWriterCertificateAtValidityBoundaries(t *testing.T) {
	pki := truststatefixture.NewPKI(t, "api.fixture.test")
	raw, err := os.ReadFile(pki.Client.CertificateFile)
	if err != nil {
		t.Fatal(err)
	}
	block, _ := pem.Decode(raw)
	if block == nil {
		t.Fatal("missing writer leaf")
	}
	leaf, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		t.Fatal(err)
	}
	pin := outcomecrypto.Digest(block.Bytes)
	ca, err := os.ReadFile(pki.Client.CAFile)
	if err != nil {
		t.Fatal(err)
	}
	for _, c := range []struct {
		at   time.Time
		want bool
	}{
		{leaf.NotBefore.Add(-time.Nanosecond), false}, {leaf.NotBefore, true},
		{leaf.NotAfter.Add(-time.Nanosecond), true}, {leaf.NotAfter, false},
	} {
		_, err := secureprofile.Client(pki.Client, outcomecrypto.Digest(ca), pin, c.at)
		if got := err == nil; got != c.want {
			t.Errorf("writer at %s: valid=%t, want %t", c.at, got, c.want)
		}
	}
}
