package main

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/dsse"
)

func input(t *testing.T) ([]string, string, ed25519.PublicKey) {
	t.Helper()
	key := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{7}, 32))
	body := []byte("exact signed bytes\n")
	envelope, err := dsse.Sign(context.Background(), "application/example", body, "unsigned-hint", key)
	if err != nil {
		t.Fatal(err)
	}
	public := key.Public().(ed25519.PublicKey)
	der, err := x509.MarshalPKIXPublicKey(public)
	if err != nil {
		t.Fatal(err)
	}
	directory := t.TempDir()
	envfile := filepath.Join(directory, "envelope.json")
	pubfile := filepath.Join(directory, "public.pem")
	if err := os.WriteFile(envfile, envelope, 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(pubfile, pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: der}), 0600); err != nil {
		t.Fatal(err)
	}
	sum := sha256.Sum256(body)
	return []string{"--envelope", envfile, "--public-key", pubfile, "--payload-type", "application/example", "--payload-sha256", "sha256:" + hex.EncodeToString(sum[:])}, directory, public
}

func TestVerifierCLI(t *testing.T) {
	args, _, public := input(t)
	var out, diagnostic bytes.Buffer
	code := run(context.Background(), args, &out, &diagnostic)
	if code != 0 || diagnostic.Len() != 0 {
		t.Fatalf("CLI: %d %s", code, &diagnostic)
	}
	var got map[string]string
	if err := json.Unmarshal(out.Bytes(), &got); err != nil {
		t.Fatal(err)
	}
	digest := sha256.Sum256(public)
	if len(got) != 4 || got["signature"] != "valid" || got["payloadType"] != args[5] || got["payloadSHA256"] != args[7] ||
		got["publicKeySHA256"] != "sha256:"+hex.EncodeToString(digest[:]) {
		t.Fatalf("wrong signature-only output: %s", &out)
	}
	if strings.Contains(out.String(), "succeeded") || strings.Contains(out.String(), "exact signed bytes") {
		t.Fatal("CLI invented outcome or leaked payload")
	}
}

func TestVerifierCLIFailures(t *testing.T) {
	for _, name := range []string{"missing-flags", "positional", "wrong-digest", "wrong-type", "missing-envelope", "bad-key", "extra-key", "private-key", "wrong-algorithm", "oversize-key", "oversize-envelope", "cancelled"} {
		t.Run(name, func(t *testing.T) {
			args, dir, _ := input(t)
			ctx := context.Background()
			want := 2
			switch name {
			case "missing-flags":
				args = nil
			case "positional":
				args = append(args, "unexpected")
			case "wrong-digest":
				args[7] = "sha256:" + strings.Repeat("0", 64)
				want = 1
			case "wrong-type":
				args[5] = "application/other"
				want = 1
			case "missing-envelope":
				args[1] = filepath.Join(dir, "missing")
			case "bad-key":
				os.WriteFile(args[3], []byte("not a key"), 0600)
			case "extra-key":
				data, _ := os.ReadFile(args[3])
				os.WriteFile(args[3], append(data, data...), 0600)
			case "private-key":
				os.WriteFile(args[3], pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: []byte("TEST-ONLY-PRIVATE-CONTENT")}), 0600)
			case "wrong-algorithm":
				key, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
				der, _ := x509.MarshalPKIXPublicKey(&key.PublicKey)
				os.WriteFile(args[3], pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: der}), 0600)
			case "oversize-key":
				os.WriteFile(args[3], bytes.Repeat([]byte("x"), 16385), 0600)
			case "oversize-envelope":
				os.WriteFile(args[1], bytes.Repeat([]byte("x"), (2<<20)+1), 0600)
			case "cancelled":
				cancelled, cancel := context.WithCancel(ctx)
				cancel()
				ctx = cancelled
				want = 1
			}
			var out, diagnostic bytes.Buffer
			if code := run(ctx, args, &out, &diagnostic); code != want || out.Len() != 0 || diagnostic.Len() == 0 {
				t.Fatalf("CLI leaked success: %d %s %s", code, &out, &diagnostic)
			}
			if strings.Contains(diagnostic.String(), "TEST-ONLY-PRIVATE-CONTENT") {
				t.Fatal("key content leaked")
			}
		})
	}
}

// brokenWriter makes output fail after a verification attempt. The command tests use it
// to check how reporting errors affect the caller's result.
type brokenWriter struct{}

func (brokenWriter) Write([]byte) (int, error) { return 0, errors.New("unavailable output") }
func TestVerifierCLIOutputAndHelp(t *testing.T) {
	args, _, _ := input(t)
	var diagnostic bytes.Buffer
	if code := run(context.Background(), args, brokenWriter{}, &diagnostic); code != 2 {
		t.Fatalf("output failure: %d", code)
	}
	var out bytes.Buffer
	diagnostic.Reset()
	if code := run(context.Background(), []string{"--help"}, &out, &diagnostic); code != 0 || out.Len() != 0 {
		t.Fatalf("help: %d", code)
	}
}
