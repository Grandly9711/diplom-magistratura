package main

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	codec "pipeline-tool/internal/aprime/adapters/releasecrypto"
	app "pipeline-tool/internal/aprime/application/releaseauth"
)

// testClock supplies a fixed assessment time to the release-check command so signature
// validity cases are independent of the machine's wall clock.
type testClock struct{ now time.Time }

func (c testClock) Now(context.Context) (time.Time, error) { return c.now, nil }

// cliInput creates only temporary, test-key inputs for the real composition path;
// the command receives a public key and independent policy files, never a signer.
func cliInput(t *testing.T) ([]string, testClock) {
	t.Helper()
	now := time.Date(2026, 11, 6, 12, 0, 0, 0, time.UTC)
	hash := "sha256:" + strings.Repeat("a", 64)
	key := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{29}, 32))
	pub := key.Public().(ed25519.PublicKey)
	a := app.Authority{ControlDomainID: "domain-1", KeyID: "key-1", Principal: "release-bot", Purpose: "release_authority", Status: "active", TrustEpoch: 3, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), PublicKeyDigest: codec.Digest(pub)}
	e := app.Expected{ControlDomainID: "domain-1", CanonicalizationVersion: "example-spec/v1", PredicateType: "https://example.invalid/release-authorization/v1", ArtifactDigest: hash, SpecDigest: hash, ClusterIdentity: hash, Namespace: "ns", ResourceName: "release", DeploymentName: "app", Container: "app", ClientRequestID: "request-1", SourceRevision: strings.Repeat("a", 40), AuthorizationLocator: "release-1", TransportProfile: "direct_mtls", AllowedConfigRepositories: []string{"https://git.example.test/config"}, TrustEpoch: 3}
	c := app.Claims{ControlDomainID: "domain-1", CanonicalizationVersion: "example-spec/v1", Principal: a.Principal, ReleaseAuthorityKeyID: a.KeyID, AuthorizationLocator: e.AuthorizationLocator, SourceRevision: e.SourceRevision, IntentRevision: strings.Repeat("b", 40), ConfigRepository: e.AllowedConfigRepositories[0], SpecDigest: hash, ClusterIdentity: hash, Namespace: e.Namespace, ResourceName: e.ResourceName, DeploymentName: e.DeploymentName, Container: e.Container, ClientRequestID: e.ClientRequestID, TransportProfile: e.TransportProfile, NotAfter: now.Add(11 * time.Minute), Action: "deploy"}
	document := map[string]any{"_type": app.StatementType, "predicateType": e.PredicateType, "subject": []any{map[string]any{"digest": map[string]string{"sha256": strings.Repeat("a", 64)}}}, "predicate": c}
	payload, _ := json.Marshal(document)
	envelope, err := dsse.Sign(context.Background(), app.PayloadType, payload, "untrusted-hint", key)
	if err != nil {
		t.Fatal(err)
	}
	der, _ := x509.MarshalPKIXPublicKey(pub)
	directory := t.TempDir()
	write := func(name string, data []byte) string {
		path := filepath.Join(directory, name)
		if err := os.WriteFile(path, data, 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	eData, _ := json.Marshal(e)
	aData, _ := json.Marshal(a)
	return []string{"--envelope", write("envelope.json", envelope), "--payload", write("payload.json", payload), "--payload-sha256", codec.Digest(payload), "--expected", write("expected.json", eData), "--authority", write("authority.json", aData), "--public-key", write("public.pem", pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: der}))}, testClock{now}
}

func TestCLIValidAndNoRawMaterial(t *testing.T) {
	args, clock := cliInput(t)
	var out, diagnostic bytes.Buffer
	if code := run(context.Background(), args, &out, &diagnostic, clock); code != 0 || diagnostic.Len() != 0 {
		t.Fatalf("release CLI refused: %d %s", code, &diagnostic)
	}
	var result map[string]any
	if json.Unmarshal(out.Bytes(), &result) != nil || result["result"] != "verified" || result["clientRequestID"] != "request-1" {
		t.Fatalf("bad receipt: %s", &out)
	}
	for _, forbidden := range []string{"BEGIN", "signatures", "succeeded", "sourceRevision"} {
		if strings.Contains(out.String(), forbidden) {
			t.Fatal("raw material or outcome leaked")
		}
	}
}
func TestCLIFailuresReturnNoReceipt(t *testing.T) {
	for _, fault := range []string{"missing", "positional", "digest", "context", "purpose", "expired", "authority-alias", "private-key", "cancelled", "oversize", "unavailable"} {
		t.Run(fault, func(t *testing.T) {
			args, clock := cliInput(t)
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			want := 1
			switch fault {
			case "missing":
				args = nil
				want = 2
			case "positional":
				args = append(args, "unexpected")
				want = 2
			case "digest":
				args[5] = "sha256:" + strings.Repeat("0", 64)
			case "context":
				data, _ := os.ReadFile(args[7])
				os.WriteFile(args[7], bytes.Replace(data, []byte(`"request-1"`), []byte(`"other"`), 1), 0600)
			case "purpose":
				data, _ := os.ReadFile(args[9])
				os.WriteFile(args[9], bytes.Replace(data, []byte(`"release_authority"`), []byte(`"observation_witness"`), 1), 0600)
			case "expired":
				clock.now = clock.now.Add(11 * time.Minute)
			case "authority-alias":
				data, _ := os.ReadFile(args[9])
				os.WriteFile(args[9], bytes.Replace(data, []byte(`"purpose":`), []byte(`"Purpose":`), 1), 0600)
				want = 2
			case "private-key":
				os.WriteFile(args[11], []byte("-----BEGIN PRIVATE KEY-----\nTEST-ONLY-SECRET\n-----END PRIVATE KEY-----"), 0600)
				want = 2
			case "cancelled":
				cancel()
			case "oversize":
				os.WriteFile(args[1], bytes.Repeat([]byte("x"), app.MaxEnvelopeBytes+1), 0600)
				want = 2
			case "unavailable":
				args[3] = filepath.Join(t.TempDir(), "missing")
				want = 2
			}
			var out, diagnostic bytes.Buffer
			if code := run(ctx, args, &out, &diagnostic, clock); code != want || out.Len() != 0 || diagnostic.Len() == 0 {
				t.Fatalf("failure emitted receipt: %d %s %s", code, &out, &diagnostic)
			}
			if strings.Contains(diagnostic.String(), "TEST-ONLY-SECRET") {
				t.Fatal("private input disclosed")
			}
		})
	}
}
