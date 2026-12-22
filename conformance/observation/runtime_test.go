// Package observation_test composes the real adapters against an owned TLS
// fixture. These tests prove client/parser/crypto behavior, never a live kind API.
package observation_test

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"io"
	"log"
	"math/big"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/kubeobserve"
	codec "pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	obs "pipeline-tool/internal/aprime/application/observation"
)

const id = "00000000-0000-0000-0000-000000000001"
const deployment = `{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"app","namespace":"scope-a","uid":"incarnation-2","resourceVersion":"000123opaque","generation":2,"creationTimestamp":"2026-10-01T00:00:00Z","managedFields":[{"manager":"fixture"}]}}`
const absent = `{"apiVersion":"v1","kind":"Status","reason":"NotFound","code":404,"details":{"name":"app","group":"apps","kind":"deployments"}}`

// fixture owns the local observation server and its trust configuration. It records hit
// counts and request URIs so a test can relate the signed snapshot to the exact
// Kubernetes read.
type fixture struct {
	server  *httptest.Server
	options securetls.Options
	scope   obs.Scope
	hits    atomic.Int32
	uri     string
}

func ownedTLS(t *testing.T, handler http.HandlerFunc) *fixture {
	t.Helper()
	now := time.Now()
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "fixture root"}, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	caDER, err := x509.CreateCertificate(rand.Reader, ca, ca, pub, key)
	if err != nil {
		t.Fatal(err)
	}
	ca, err = x509.ParseCertificate(caDER)
	if err != nil {
		t.Fatal(err)
	}
	issue := func(serial int64, cn string, usage x509.ExtKeyUsage) ([]byte, ed25519.PrivateKey) {
		p, k, _ := ed25519.GenerateKey(rand.Reader)
		template := &x509.Certificate{SerialNumber: big.NewInt(serial), Subject: pkix.Name{CommonName: cn}, DNSNames: []string{cn}, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{usage}}
		der, e := x509.CreateCertificate(rand.Reader, template, ca, p, key)
		if e != nil {
			t.Fatal(e)
		}
		return der, k
	}
	serverDER, serverKey := issue(2, "api.fixture.test", x509.ExtKeyUsageServerAuth)
	clientDER, clientKey := issue(3, "witness", x509.ExtKeyUsageClientAuth)
	keyPEM := func(k ed25519.PrivateKey) []byte {
		der, e := x509.MarshalPKCS8PrivateKey(k)
		if e != nil {
			t.Fatal(e)
		}
		return pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: der})
	}
	certPEM := func(der []byte) []byte { return pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: der}) }
	dir := t.TempDir()
	write := func(name string, data []byte) string {
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, data, 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	f := &fixture{}
	f.options = securetls.Options{CAFile: write("ca.pem", certPEM(caDER)), CertificateFile: write("witness.pem", certPEM(clientDER)), KeyFile: write("witness.key", keyPEM(clientKey)), ServerName: "api.fixture.test"}
	roots := x509.NewCertPool()
	roots.AddCert(ca)
	pair, e := tls.X509KeyPair(certPEM(serverDER), keyPEM(serverKey))
	if e != nil {
		t.Fatal(e)
	}
	leaf, _ := x509.ParseCertificate(serverDER)
	f.options.LeafSPKIDigest = codec.Digest(leaf.RawSubjectPublicKeyInfo)
	f.server = httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { f.hits.Add(1); f.uri = r.RequestURI; handler(w, r) }))
	f.server.Config.ErrorLog = log.New(io.Discard, "", 0)
	f.server.TLS = &tls.Config{MinVersion: tls.VersionTLS13, Certificates: []tls.Certificate{pair}, ClientCAs: roots, ClientAuth: tls.RequireAndVerifyClientCert}
	f.server.StartTLS()
	t.Cleanup(f.server.Close)
	f.scope = obs.Scope{StoreID: id, ClusterID: id, Namespace: "scope-a", Deployment: "app", Container: "app", EndpointDigest: codec.Digest([]byte(f.server.URL)), LeafSPKIDigest: f.options.LeafSPKIDigest}
	return f
}
func (f *fixture) challenge() obs.Challenge {
	return obs.Challenge{APIGroup: "apps", APIResource: "deployments", Namespace: "scope-a", Name: "app", EndpointDigest: f.scope.EndpointDigest, LeafSPKIDigest: f.scope.LeafSPKIDigest}
}

func TestFreshExactRead(t *testing.T) {
	t.Setenv("HTTPS_PROXY", "http://127.0.0.1:1")
	t.Setenv("KUBECONFIG", "/must-not-read")
	f := ownedTLS(t, func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		io.WriteString(w, deployment)
	})
	reader, err := kubeobserve.New(f.server.URL, f.options, f.scope)
	if err != nil {
		t.Fatal(err)
	}
	got, err := reader.Read(context.Background(), f.challenge())
	if err != nil {
		t.Fatal(err)
	}
	if got.Presence != "present" || got.UID != "incarnation-2" || got.ResourceVersion != "000123opaque" || got.ResponseDigest != codec.Digest([]byte(deployment)) || f.uri != "/apis/apps/v1/namespaces/scope-a/deployments/app" {
		t.Fatalf("fresh exact read lost identity or URI: %+v %q", got, f.uri)
	}
}
func TestTLSBeforeHTTPRequest(t *testing.T) {
	for _, fault := range []string{"pin", "name", "ca"} {
		t.Run(fault, func(t *testing.T) {
			f := ownedTLS(t, func(w http.ResponseWriter, r *http.Request) { io.WriteString(w, "reached") })
			switch fault {
			case "pin":
				f.options.LeafSPKIDigest = codec.Digest([]byte("other public key"))
				f.scope.LeafSPKIDigest = f.options.LeafSPKIDigest
			case "name":
				f.options.ServerName = "other.fixture.test"
			case "ca":
				other := ownedTLS(t, func(http.ResponseWriter, *http.Request) {})
				f.options.CAFile = other.options.CAFile
			}
			reader, err := kubeobserve.New(f.server.URL, f.options, f.scope)
			if err != nil {
				t.Fatal(err)
			}
			_, err = reader.Read(context.Background(), f.challenge())
			if err == nil || f.hits.Load() != 0 {
				t.Fatalf("%s trust failure sent an HTTP request: err=%v hits=%d", fault, err, f.hits.Load())
			}
		})
	}
}
func TestPinBindingAtConstruction(t *testing.T) {
	f := ownedTLS(t, func(http.ResponseWriter, *http.Request) {})
	f.scope.LeafSPKIDigest = codec.Digest([]byte("signed but unchecked pin"))
	if _, err := kubeobserve.New(f.server.URL, f.options, f.scope); err == nil {
		t.Fatal("signed pin differs from checked pin")
	}
}
func TestReadFailuresNeverMeanAbsence(t *testing.T) {
	cases := []struct {
		name                    string
		status                  int
		body, content, encoding string
	}{
		{"forbidden", 403, absent, "application/json", ""}, {"server", 500, absent, "application/json", ""},
		{"redirect", 302, absent, "application/json", ""}, {"bare404", 404, `{}`, "application/json", ""},
		{"wrongName404", 404, strings.ReplaceAll(absent, `"app"`, `"other"`), "application/json", ""},
		{"wrongType", 404, absent, "text/plain", ""}, {"gzip", 404, absent, "application/json", "gzip"},
		{"alias", 200, strings.Replace(deployment, `"metadata":`, `"Metadata":`, 1), "application/json", ""},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			f := ownedTLS(t, func(w http.ResponseWriter, r *http.Request) {
				w.Header().Set("Content-Type", c.content)
				if c.encoding != "" {
					w.Header().Set("Content-Encoding", c.encoding)
				}
				w.Header().Set("Location", "https://must-not-follow.invalid/")
				w.WriteHeader(c.status)
				io.WriteString(w, c.body)
			})
			reader, e := kubeobserve.New(f.server.URL, f.options, f.scope)
			if e != nil {
				t.Fatal(e)
			}
			got, e := reader.Read(context.Background(), f.challenge())
			if e == nil || got.Presence != "" {
				t.Fatalf("read failure became observation: %+v %v", got, e)
			}
		})
	}
	t.Run("timeout", func(t *testing.T) {
		f := ownedTLS(t, func(w http.ResponseWriter, r *http.Request) { <-r.Context().Done() })
		reader, e := kubeobserve.New(f.server.URL, f.options, f.scope)
		if e != nil {
			t.Fatal(e)
		}
		ctx, cancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
		defer cancel()
		got, e := reader.Read(ctx, f.challenge())
		if e == nil || got.Presence != "" {
			t.Fatalf("timeout became absence: %+v %v", got, e)
		}
	})
	t.Run("exact404", func(t *testing.T) {
		f := ownedTLS(t, func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(404)
			io.WriteString(w, absent)
		})
		reader, e := kubeobserve.New(f.server.URL, f.options, f.scope)
		if e != nil {
			t.Fatal(e)
		}
		got, e := reader.Read(context.Background(), f.challenge())
		if e != nil || got.Presence != "absent" || got.UID != "" {
			t.Fatalf("exact 404 refused: %+v %v", got, e)
		}
	})
}

func TestSavedBytesAndWitnessPurpose(t *testing.T) {
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	signer, _ := codec.NewSigner(id, key)
	trust := obs.Trust{KeyID: id, Purpose: "observation_witness", PublicKey: pub, KeyDigest: codec.Digest(pub)}
	message := obs.Message{KeyID: id, Challenge: obs.Challenge{Version: obs.Version, RequestID: id, Nonce: strings.Repeat("n", 32)}, Snapshot: obs.Snapshot{Presence: "absent", ResponseDigest: codec.Digest([]byte(absent)), ObservedAt: time.Now().UTC()}}
	signed, err := signer.Sign(context.Background(), message)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = (codec.Verifier{}).Verify(context.Background(), signed, trust); err != nil {
		t.Fatal(err)
	}
	for _, fault := range []string{"payload", "envelope", "controllerKey", "payloadType", "payloadDigest", "signatureDigest", "alias"} {
		t.Run(fault, func(t *testing.T) {
			bad := signed
			bad.Payload = append([]byte(nil), signed.Payload...)
			bad.Envelope = append([]byte(nil), signed.Envelope...)
			anchor := trust
			switch fault {
			case "payload":
				bad.Payload[0] ^= 1
			case "envelope":
				bad.Envelope[len(bad.Envelope)/2] ^= 1
			case "controllerKey":
				anchor.PublicKey, _, _ = ed25519.GenerateKey(rand.Reader)
				anchor.KeyDigest = codec.Digest(anchor.PublicKey)
			case "payloadType":
				bad.Envelope, _ = dsse.Sign(context.Background(), "application/vnd.aprime.controller+json", bad.Payload, id, key)
			case "payloadDigest":
				bad.PayloadDigest = codec.Digest([]byte("other"))
			case "signatureDigest":
				bad.SignatureDigest = codec.Digest([]byte("other"))
			case "alias":
				bad.Payload = []byte(strings.Replace(string(bad.Payload), `"keyId":`, `"KeyId":`, 1))
				bad.PayloadDigest = codec.Digest(bad.Payload)
				bad.Envelope, _ = dsse.Sign(context.Background(), obs.PayloadType, bad.Payload, id, key)
				var w struct{ Signatures []struct{ Sig string } }
				json.Unmarshal(bad.Envelope, &w)
				b, _ := base64.StdEncoding.DecodeString(w.Signatures[0].Sig)
				bad.SignatureDigest = codec.Digest(b)
			}
			if _, e := (codec.Verifier{}).Verify(context.Background(), bad, anchor); e == nil {
				t.Fatal("altered saved bytes or key purpose accepted")
			}
		})
	}
}

func TestRootSignedTrust(t *testing.T) {
	root, key, _ := ed25519.GenerateKey(rand.Reader)
	witness, _, _ := ed25519.GenerateKey(rand.Reader)
	now := time.Now().UTC()
	doc := codec.TrustDocument{Version: "aprime-witness-trust/v1", KeyID: id, Purpose: "observation_witness", PublicKey: base64.StdEncoding.EncodeToString(witness), Epoch: 1, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour)}
	payload, _ := json.Marshal(doc)
	envelope, e := dsse.Sign(context.Background(), codec.TrustPayloadType, payload, "operator-root", key)
	if e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(t.TempDir(), "trust.dsse.json")
	os.WriteFile(path, envelope, 0600)
	trust, e := codec.ReadTrust(context.Background(), path, codec.Digest(envelope), root)
	if e != nil || trust.KeyDigest != codec.Digest(witness) {
		t.Fatalf("trusted bundle rejected: %+v %v", trust, e)
	}
	wrong, _, _ := ed25519.GenerateKey(rand.Reader)
	if _, e = codec.ReadTrust(context.Background(), path, codec.Digest(envelope), wrong); e == nil {
		t.Fatal("foreign root accepted")
	}
	if _, e = codec.ReadTrust(context.Background(), path, codec.Digest([]byte("other")), root); e == nil {
		t.Fatal("external bundle pin ignored")
	}
}
