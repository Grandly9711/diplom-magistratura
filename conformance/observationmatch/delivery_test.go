package observationmatch_test

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strconv"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	"pipeline-tool/internal/aprime/adapters/truststatefile"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
)

type deliverySource struct {
	body  []byte
	err   error
	after func()
}

func (s deliverySource) Fetch(context.Context) ([]byte, error) {
	if s.after != nil {
		s.after()
	}
	return bytes.Clone(s.body), s.err
}

type deliveryReader struct {
	body  []byte
	calls atomic.Int32
	err   error
}

func (r *deliveryReader) Read(context.Context) ([]byte, error) {
	r.calls.Add(1)
	return bytes.Clone(r.body), r.err
}

// deliveryPKI uses actual ephemeral X.509/TLS with test-only transport keys,
// distinct from the actual root signatures in the reused checkpoint fixture.
type deliveryPKI struct {
	dir       string
	server    securetls.ServerOptions
	client    securetls.Options
	clientPin string
}

func newDeliveryPKI(t *testing.T, names ...string) *deliveryPKI {
	t.Helper()
	serverName := "feed.fixture.test"
	if len(names) != 0 {
		serverName = names[0]
	}
	dir := t.TempDir()
	p := &deliveryPKI{dir: dir}
	now := time.Now().UTC()
	caKey := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{81}, 32))
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "test-feed-CA"}, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	raw, err := x509.CreateCertificate(rand.Reader, ca, ca, caKey.Public(), caKey)
	if err != nil {
		t.Fatal(err)
	}
	ca, err = x509.ParseCertificate(raw)
	if err != nil {
		t.Fatal(err)
	}
	write := func(name string, b []byte) string {
		t.Helper()
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, b, 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	caPath := write("ca.pem", pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: raw}))
	for i, name := range []string{"server", "reader", "intruder"} {
		key := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{byte(82 + i)}, 32))
		usage := []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}
		if i == 0 {
			usage = []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}
		}
		c := &x509.Certificate{SerialNumber: big.NewInt(int64(i + 2)), Subject: pkix.Name{CommonName: name}, DNSNames: []string{serverName}, NotBefore: now.Add(-time.Minute), NotAfter: now.Add(time.Hour), KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: usage}
		raw, err = x509.CreateCertificate(rand.Reader, c, ca, key.Public(), caKey)
		if err != nil {
			t.Fatal(err)
		}
		certPath := write(name+".pem", pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: raw}))
		private, err := x509.MarshalPKCS8PrivateKey(key)
		if err != nil {
			t.Fatal(err)
		}
		keyPath := write(name+".key", pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: private}))
		pub, err := x509.MarshalPKIXPublicKey(key.Public())
		if err != nil {
			t.Fatal(err)
		}
		pin := (trustcheckpointfile.Codec{}).Digest(pub)
		if i == 0 {
			p.server = securetls.ServerOptions{CAFile: caPath, CertificateFile: certPath, KeyFile: keyPath}
			p.client.ServerName = serverName
			p.client.LeafSPKIDigest = pin
		}
		if i == 1 {
			p.client.CAFile = caPath
			p.client.CertificateFile = certPath
			p.client.KeyFile = keyPath
			p.clientPin = pin
			p.server.ClientSPKIDigest = pin
		}
	}
	return p
}
func (p *deliveryPKI) clientTLS(t *testing.T, change func(*securetls.Options)) *tls.Config {
	t.Helper()
	o := p.client
	if change != nil {
		change(&o)
	}
	cfg, err := securetls.New(o)
	if err != nil {
		t.Fatal(err)
	}
	return cfg
}
func (p *deliveryPKI) serverTLS(t *testing.T) *tls.Config {
	t.Helper()
	cfg, err := securetls.Server(p.server)
	if err != nil {
		t.Fatal(err)
	}
	return cfg
}
func deliveryPort(t *testing.T) uint16 {
	t.Helper()
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	port := l.Addr().(*net.TCPAddr).Port
	_ = l.Close()
	return uint16(port)
}
func deliveryHTTPClient(t *testing.T, p *deliveryPKI, port uint16, sid string, change func(*securetls.Options)) *truststatehttp.Client {
	t.Helper()
	c, err := truststatehttp.NewClient(truststatehttp.ClientOptions{Address: "127.0.0.1", Port: port, StreamID: sid, TLS: p.clientTLS(t, change)})
	if err != nil {
		t.Fatal(err)
	}
	return c
}
func startDeliveryServer(t *testing.T, p *deliveryPKI, sid string, r truststatehttp.Reader) uint16 {
	t.Helper()
	return startDeliveryServerAt(t, p, sid, r, 0)
}
func startDeliveryServerAt(t *testing.T, p *deliveryPKI, sid string, r truststatehttp.Reader, authorityPort uint16) uint16 {
	t.Helper()
	port := deliveryPort(t)
	s, err := truststatehttp.OpenServer(truststatehttp.ServerOptions{Address: "127.0.0.1", Port: port, AuthorityPort: authorityPort, ServerName: p.client.ServerName, StreamID: sid, TLS: p.serverTLS(t)}, r)
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() { done <- s.Serve(ctx) }()
	t.Cleanup(func() {
		cancel()
		_ = s.Close()
		select {
		case <-done:
		case <-time.After(4 * time.Second):
			t.Fatal("feed server failed to close")
		}
	})
	return port
}
func deliveryRefused(t *testing.T, f *checkpointFixture, source delivery.Source, name string) {
	t.Helper()
	s, err := delivery.New(source, f.service(t), current.Witness)
	if err != nil {
		t.Fatal(err)
	}
	if r, err := s.Fetch(context.Background()); err == nil || r.Floor.Sequence != 0 {
		t.Fatalf("delivery refusal missing: %s", name)
	}
}
func TestDeliveryActualTLSRootAndIndependentPersistence(t *testing.T) {
	f, m, _ := floorFixture(t)
	p := newDeliveryPKI(t)
	r := &deliveryReader{body: f.bundle(t, 1, 4, 1, "revoked", nil, nil)}
	port := startDeliveryServer(t, p, f.c.Trust.WitnessState.SnapshotID, r)
	client := deliveryHTTPClient(t, p, port, f.c.Trust.WitnessState.SnapshotID, nil)
	s, err := delivery.New(client, f.service(t), current.Witness)
	if err != nil {
		t.Fatal(err)
	}
	receipt, err := s.Fetch(context.Background())
	if err != nil || receipt.Witness.Status != "revoked" || receipt.Floor != m.r.Floor || f.head(t).Sequence != m.r.Floor.Sequence || r.calls.Load() != 1 {
		t.Fatal("actual TLS/fenced adoption failed", err)
	}
	f.clock.now = f.clock.now.Add(31 * time.Second)
	if _, err = s.Fetch(context.Background()); err != nil {
		t.Fatal("known expired deny replay failed", err)
	}
	currentVerifyRefused(t, f, "network-delivered-deny")
}
func TestDeliveryTLSRefusals(t *testing.T) {
	for _, fault := range []string{"server-pin", "server-name", "client-pin", "wrong-route"} {
		t.Run(fault, func(t *testing.T) {
			f, m, _ := floorFixture(t)
			p := newDeliveryPKI(t)
			reader := &deliveryReader{body: f.bundle(t, 1, 4, 1, "revoked", nil, nil)}
			sid := f.c.Trust.WitnessState.SnapshotID
			port := startDeliveryServer(t, p, sid, reader)
			requested := sid
			change := func(o *securetls.Options) {
				switch fault {
				case "server-pin":
					o.LeafSPKIDigest = "sha256:" + string(bytes.Repeat([]byte{'f'}, 64))
				case "server-name":
					o.ServerName = "foreign.fixture.test"
				case "client-pin":
					o.CertificateFile = filepath.Join(p.dir, "intruder.pem")
					o.KeyFile = filepath.Join(p.dir, "intruder.key")
				}
			}
			if fault == "wrong-route" {
				requested = "00000000-0000-0000-0000-00000000ffff"
			}
			client := deliveryHTTPClient(t, p, port, requested, change)
			deliveryRefused(t, f, client, fault)
			if m.advances != 0 || f.head(t).Sequence != 1 {
				t.Fatal("failed transport reached persistence")
			}
		})
	}
}
func TestDeliveryHTTPRefusals(t *testing.T) {
	for _, fault := range []string{"status", "redirect", "empty", "encoding", "content-type", "oversized", "truncated", "slow"} {
		t.Run(fault, func(t *testing.T) {
			f, m, _ := floorFixture(t)
			p := newDeliveryPKI(t)
			body := f.bundle(t, 1, 4, 1, "revoked", nil, nil)
			var hits atomic.Int32
			release := make(chan struct{})
			defer close(release)
			server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				hits.Add(1)
				w.Header().Set("Content-Type", "application/json")
				switch fault {
				case "status":
					w.WriteHeader(http.StatusAccepted)
				case "redirect":
					if r.URL.Path != "/redirected" {
						w.Header().Set("Location", "/redirected")
						w.WriteHeader(http.StatusFound)
						return
					}
				case "empty":
					w.WriteHeader(http.StatusNoContent)
					return
				case "encoding":
					w.Header().Set("Content-Encoding", "gzip")
				case "content-type":
					w.Header().Set("Content-Type", "text/plain")
				case "oversized":
					body = bytes.Repeat([]byte{'x'}, 65537)
				case "truncated":
					w.Header().Set("Content-Length", strconv.Itoa(len(body)+100))
				case "slow":
					select {
					case <-r.Context().Done():
					case <-release:
					}
					return
				}
				_, _ = w.Write(body)
			}))
			server.TLS = p.serverTLS(t)
			server.StartTLS()
			t.Cleanup(server.Close)
			_, ps, err := net.SplitHostPort(server.Listener.Addr().String())
			if err != nil {
				t.Fatal(err)
			}
			n, _ := strconv.Atoi(ps)
			client := deliveryHTTPClient(t, p, uint16(n), f.c.Trust.WitnessState.SnapshotID, nil)
			if fault == "slow" {
				ctx, cancel := context.WithTimeout(context.Background(), 40*time.Millisecond)
				defer cancel()
				if b, err := client.Fetch(ctx); err == nil || len(b) != 0 {
					t.Fatal("slow response accepted")
				}
			} else {
				deliveryRefused(t, f, client, fault)
			}
			if m.advances != 0 || f.head(t).Sequence != 1 {
				t.Fatal("invalid HTTP response reached persistence")
			}
			if fault == "redirect" && hits.Load() != 1 {
				t.Fatal("redirect caused hidden followup")
			}
		})
	}
}
func TestDeliveryUncertainSourceRefuses(t *testing.T) {
	f, m, _ := floorFixture(t)
	source := deliverySource{body: f.bundle(t, 1, 4, 1, "revoked", nil, nil), err: errors.New("modeled transfer completion lost")}
	deliveryRefused(t, f, source, "uncertain-source")
	if m.advances != 0 {
		t.Fatal("unconfirmed transfer changed floor")
	}
}
func TestDeliveryWrongRootRefuses(t *testing.T) {
	f, m, _ := floorFixture(t)
	body := f.bundle(t, 1, 4, 1, "revoked", nil, ed25519.NewKeyFromSeed(bytes.Repeat([]byte{99}, 32)))
	deliveryRefused(t, f, deliverySource{body: body}, "actual-root")
	if m.advances != 0 {
		t.Fatal("bad root advanced authority")
	}
}
func TestDeliveryUsesNoAmbientProxy(t *testing.T) {
	f, _, _ := floorFixture(t)
	p := newDeliveryPKI(t)
	reader := &deliveryReader{body: f.bundle(t, 1, 4, 1, "revoked", nil, nil)}
	port := startDeliveryServer(t, p, f.c.Trust.WitnessState.SnapshotID, reader)
	var proxyHits atomic.Int32
	proxy := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { proxyHits.Add(1); http.Error(w, "proxy forbidden", 502) }))
	defer proxy.Close()
	t.Setenv("HTTPS_PROXY", proxy.URL)
	t.Setenv("HTTP_PROXY", proxy.URL)
	t.Setenv("ALL_PROXY", proxy.URL)
	t.Setenv("NO_PROXY", "")
	s, err := delivery.New(deliveryHTTPClient(t, p, port, f.c.Trust.WitnessState.SnapshotID, nil), f.service(t), current.Witness)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.Fetch(context.Background()); err != nil || proxyHits.Load() != 0 {
		t.Fatal("ambient proxy influenced fixed transport", err)
	}
}
func TestDeliveryFileReaderNoAuthorityOrWrites(t *testing.T) {
	f := newCheckpointFixture(t)
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	body := f.bundle(t, 1, 4, 1, "revoked", nil, nil)
	for name, b := range map[string][]byte{"head.json": body, "lock": {}} {
		if err := os.WriteFile(filepath.Join(dir, name), b, 0600); err != nil {
			t.Fatal(err)
		}
	}
	reader, err := truststatefile.Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	got, err := reader.Read(context.Background())
	if err != nil || !bytes.Equal(got, body) {
		t.Fatal("public reader changed bytes", err)
	}
	var wire map[string]json.RawMessage
	if json.Unmarshal(got, &wire) != nil {
		t.Fatal("fixture invalid")
	}
	secret := filepath.Join(t.TempDir(), "private-marker")
	if err := os.WriteFile(secret, []byte("not public JSON"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.Remove(filepath.Join(dir, "head.json")); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(secret, filepath.Join(dir, "head.json")); err != nil {
		t.Fatal(err)
	}
	if b, err := reader.Read(context.Background()); err == nil || len(b) > 0 {
		t.Fatal("read-only feed followed a leaf symlink")
	}
}
func TestDeliveryCancellationAfterCommitRetainsDeny(t *testing.T) {
	f, m, _ := floorFixture(t)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	m.afterCommit = cancel
	s, err := delivery.New(deliverySource{body: f.bundle(t, 1, 4, 1, "revoked", nil, nil)}, f.service(t), current.Witness)
	if err != nil {
		t.Fatal(err)
	}
	if r, err := s.Fetch(ctx); err == nil || r.Floor.Sequence != 0 {
		t.Fatal("cancelled delivery returned receipt")
	}
	if m.r.Floor.Sequence != 2 {
		t.Fatal("modeled authority commit did not precede cancellation")
	}
}

// Exercise raw authenticated HTTP request targets, not a client that silently
// normalizes aliases. The exact origin-form route is the public feed contract.
func TestDeliveryServerCanonicalRequestTarget(t *testing.T) {
	p := newDeliveryPKI(t)
	sid := "00000000-0000-0000-0000-00000000f002"
	reader := &deliveryReader{body: []byte(`{"Envelope":"cHVibGlj"}`)}
	port := startDeliveryServer(t, p, sid, reader)
	host := net.JoinHostPort("feed.fixture.test", strconv.Itoa(int(port)))
	target := "/v1/trust-state/" + sid
	request := func(method, path, authority string) int {
		t.Helper()
		d := &net.Dialer{Timeout: time.Second}
		conn, err := tls.DialWithDialer(d, "tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(int(port))), p.clientTLS(t, nil))
		if err != nil {
			t.Fatal(err)
		}
		defer conn.Close()
		if err := conn.SetDeadline(time.Now().Add(2 * time.Second)); err != nil {
			t.Fatal(err)
		}
		if _, err := fmt.Fprintf(conn, "%s %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n", method, path, authority); err != nil {
			t.Fatal(err)
		}
		res, err := http.ReadResponse(bufio.NewReader(conn), nil)
		if err != nil {
			t.Fatal(err)
		}
		defer res.Body.Close()
		return res.StatusCode
	}
	if code := request("GET", target, host); code != 200 || reader.calls.Load() != 1 {
		t.Fatal("canonical request refused", code)
	}
	for _, bad := range []struct{ name, path string }{{"empty-query", target + "?"}, {"query", target + "?x=1"}, {"absolute", "https://" + host + target}, {"absolute-http", "http://" + host + target}, {"escaped", "/v1/trust-state/%30" + sid[1:]}} {
		before := reader.calls.Load()
		if code := request("GET", bad.path, host); code != 404 || reader.calls.Load() != before {
			t.Fatalf("noncanonical feed route accepted: %s", bad.name)
		}
	}
	before := reader.calls.Load()
	if code := request("POST", target, host); code != 405 || reader.calls.Load() != before {
		t.Fatal("non-GET reached public reader")
	}
	if code := request("GET", target, "foreign.fixture.test:443"); code != 404 || reader.calls.Load() != before {
		t.Fatal("foreign Host reached public reader")
	}
}
