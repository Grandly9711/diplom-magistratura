package observationmatch_test

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"encoding/pem"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/truststatehttp"
)

// expiryClock advances only by test events. Both actual TLS authentication and
// request authorization use this trusted clock; HTTP inputs cannot choose it.
type expiryClock struct{ nanos atomic.Int64 }

func (c *expiryClock) now() time.Time  { return time.Unix(0, c.nanos.Load()).UTC() }
func (c *expiryClock) set(t time.Time) { c.nanos.Store(t.UnixNano()) }

// expiryCertificate preserves the enrolled SPKI and actual CA signature while
// changing just transport-certificate validity. These keys are fixture-only.
func expiryCertificate(t *testing.T, p *deliveryPKI, ca bool, end time.Time) {
	t.Helper()
	path := p.client.CertificateFile
	if ca {
		path = p.client.CAFile
	}
	load := func(path string) *x509.Certificate {
		t.Helper()
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		block, _ := pem.Decode(data)
		if block == nil {
			t.Fatal("fixture certificate missing")
		}
		cert, err := x509.ParseCertificate(block.Bytes)
		if err != nil {
			t.Fatal(err)
		}
		return cert
	}
	cert, parent := load(path), load(p.client.CAFile)
	cert.SerialNumber = big.NewInt(100 + end.Unix())
	cert.NotAfter = end
	if ca {
		parent = cert
	}
	key := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{81}, 32))
	raw, err := x509.CreateCertificate(rand.Reader, cert, parent, cert.PublicKey, key)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: raw}), 0600); err != nil {
		t.Fatal(err)
	}
}

func expiryServer(t *testing.T, p *deliveryPKI, clock *expiryClock, reader truststatehttp.Reader) uint16 {
	t.Helper()
	port := deliveryPort(t)
	config := p.serverTLS(t)
	config.Time = clock.now
	server, err := truststatehttp.OpenServer(truststatehttp.ServerOptions{Address: "127.0.0.1", Port: port,
		ServerName: "feed.fixture.test", StreamID: "00000000-0000-0000-0000-00000000f002", TLS: config}, reader)
	if err != nil {
		t.Fatal("TLS expiry fixture setup", err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() { done <- server.Serve(ctx) }()
	t.Cleanup(func() {
		cancel()
		_ = server.Close()
		select {
		case <-done:
		case <-time.After(4 * time.Second):
			t.Error("expiry server failed to close")
		}
	})
	return port
}

// expiryChannel uses real HTTP/1.1 over one real TLS connection, with bounded
// transport errors kept separate from a required explicit Forbidden response.
type expiryChannel struct {
	conn   *tls.Conn
	reader *bufio.Reader
	port   uint16
}

func expiryDial(port uint16, config *tls.Config) (*expiryChannel, error) {
	conn, err := tls.DialWithDialer(&net.Dialer{Timeout: time.Second}, "tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(int(port))), config)
	if err != nil {
		return nil, err
	}
	return &expiryChannel{conn: conn, reader: bufio.NewReader(conn), port: port}, nil
}

func (c *expiryChannel) get() (*http.Response, []byte, error) {
	if err := c.conn.SetDeadline(time.Now().Add(2 * time.Second)); err != nil {
		return nil, nil, err
	}
	if _, err := fmt.Fprintf(c.conn, "GET /v1/trust-state/00000000-0000-0000-0000-00000000f002 HTTP/1.1\r\nHost: feed.fixture.test:%d\r\n\r\n", c.port); err != nil {
		return nil, nil, err
	}
	response, err := http.ReadResponse(c.reader, &http.Request{Method: http.MethodGet})
	if err != nil {
		return nil, nil, err
	}
	body, err := io.ReadAll(response.Body)
	_ = response.Body.Close()
	return response, body, err
}

func requireExpiryStatus(t *testing.T, c *expiryChannel, status int) {
	t.Helper()
	response, body, err := c.get()
	requireExpiryResponse(t, c, status, response, body, err)
}

func requireExpiryResponse(t *testing.T, c *expiryChannel, status int, response *http.Response, body []byte, err error) {
	t.Helper()
	if err != nil {
		t.Fatal("transport failure is not a certificate authorization refusal", err)
	}
	if response.StatusCode != status {
		t.Fatalf("authenticated-certificate-time-refusal-missing: got HTTP%d want%d", response.StatusCode, status)
	}
	if status == http.StatusForbidden {
		if !response.Close || bytes.Contains(body, []byte("Envelope")) {
			t.Fatal("expired channel not closed or snapshot disclosed")
		}
		var b [1]byte
		if _, err := c.conn.Read(b[:]); err != io.EOF {
			t.Fatalf("explicit Forbidden did not close channel: %v", err)
		}
	}
}

func TestDeliveryExpiryPersistentAuthenticatedChain(t *testing.T) {
	for _, ca := range []bool{false, true} {
		t.Run(map[bool]string{false: "leaf", true: "CA"}[ca], func(t *testing.T) {
			p := newDeliveryPKI(t)
			now := time.Now().UTC().Truncate(time.Second)
			end := now.Add(10 * time.Second)
			expiryCertificate(t, p, ca, end)
			clock := &expiryClock{}
			clock.set(now)
			reader := &deliveryReader{body: []byte(`{"Envelope":"cHVibGlj"}`)}
			port := expiryServer(t, p, clock, reader)
			config := p.clientTLS(t, nil)
			config.Time = clock.now
			channel, err := expiryDial(port, config)
			if err != nil {
				t.Fatal(err)
			}
			defer channel.conn.Close()
			for _, advance := range []time.Duration{0, 2 * time.Second, 6 * time.Second} {
				clock.set(now.Add(advance))
				requireExpiryStatus(t, channel, http.StatusOK)
			}
			before := reader.calls.Load()
			clock.set(end.Add(time.Second))
			requireExpiryStatus(t, channel, http.StatusForbidden)
			if reader.calls.Load() != before {
				t.Fatal("expired authenticated chain reached Reader.Read")
			}
		})
	}
}

// expiryBlockedReader signals actual valid-time entry, then returns only after
// an explicit expiry event. No sleep/timeout or EOF is a semantic test success.
type expiryBlockedReader struct {
	entered, release chan struct{}
	calls            atomic.Int32
}

func (r *expiryBlockedReader) Read(context.Context) ([]byte, error) {
	r.calls.Add(1)
	close(r.entered)
	<-r.release
	return []byte(`{"Envelope":"cHVibGlj"}`), nil
}

func TestDeliveryExpiryAfterBlockedRead(t *testing.T) {
	for _, ca := range []bool{false, true} {
		t.Run(map[bool]string{false: "leaf", true: "CA"}[ca], func(t *testing.T) {
			p := newDeliveryPKI(t)
			now := time.Now().UTC().Truncate(time.Second)
			end := now.Add(10 * time.Second)
			expiryCertificate(t, p, ca, end)
			clock := &expiryClock{}
			clock.set(now)
			reader := &expiryBlockedReader{entered: make(chan struct{}), release: make(chan struct{})}
			port := expiryServer(t, p, clock, reader)
			config := p.clientTLS(t, nil)
			config.Time = clock.now
			channel, err := expiryDial(port, config)
			if err != nil {
				t.Fatal(err)
			}
			defer channel.conn.Close()
			// reply transfers the observed HTTP response, body and error from the
			// asynchronous request to the test that advances the fixture clock.
			type reply struct {
				response *http.Response
				body     []byte
				err      error
			}
			done := make(chan reply, 1)
			go func() { response, body, err := channel.get(); done <- reply{response, body, err} }()
			select {
			case <-reader.entered:
			case <-time.After(time.Second):
				close(reader.release)
				t.Fatal("valid-time Reader.Read never started")
			}
			clock.set(end.Add(time.Second))
			close(reader.release)
			select {
			case result := <-done:
				requireExpiryResponse(t, channel, http.StatusForbidden, result.response, result.body, result.err)
			case <-time.After(3 * time.Second):
				t.Fatal("blocked expiry request did not finish")
			}
			if reader.calls.Load() != 1 {
				t.Fatal("unexpected Reader.Read count")
			}
		})
	}
}

func TestDeliveryExpiryRenewedSameSPKIDoesNotRenewOldChannel(t *testing.T) {
	p := newDeliveryPKI(t)
	now := time.Now().UTC().Truncate(time.Second)
	end := now.Add(10 * time.Second)
	expiryCertificate(t, p, false, end)
	clock := &expiryClock{}
	clock.set(now)
	reader := &deliveryReader{body: []byte(`{"Envelope":"cHVibGlj"}`)}
	port := expiryServer(t, p, clock, reader)
	oldConfig := p.clientTLS(t, nil)
	oldConfig.Time = clock.now
	old, err := expiryDial(port, oldConfig)
	if err != nil {
		t.Fatal(err)
	}
	defer old.conn.Close()
	requireExpiryStatus(t, old, http.StatusOK)
	clock.set(end.Add(time.Second))
	// TLS1.3 client auth rejection may arrive at first read, after Dial returns.
	fresh, freshErr := expiryDial(port, oldConfig)
	if freshErr == nil {
		defer fresh.conn.Close()
		_, _, freshErr = fresh.get()
	}
	if freshErr == nil || !strings.Contains(freshErr.Error(), "expired certificate") {
		t.Fatalf("fresh certificate was not refused specifically for expiry: %v", freshErr)
	}
	if reader.calls.Load() != 1 {
		t.Fatal("fresh expired certificate reached Reader")
	}
	expiryCertificate(t, p, false, now.Add(time.Hour))
	newConfig := p.clientTLS(t, nil)
	newConfig.Time = clock.now
	renewed, err := expiryDial(port, newConfig)
	if err != nil {
		t.Fatal("renewed same-SPKI fixture refused", err)
	}
	defer renewed.conn.Close()
	requireExpiryStatus(t, renewed, http.StatusOK)
	before := reader.calls.Load()
	requireExpiryStatus(t, old, http.StatusForbidden)
	if reader.calls.Load() != before {
		t.Fatal("renewal retroactively extended old channel")
	}
	requireExpiryStatus(t, renewed, http.StatusOK)
}

func TestDeliveryExpiryRejectsDynamicHandshakeClock(t *testing.T) {
	p := newDeliveryPKI(t)
	config := p.serverTLS(t)
	config.GetConfigForClient = func(*tls.ClientHelloInfo) (*tls.Config, error) { return nil, nil }
	reader := &deliveryReader{body: []byte(`{"Envelope":"cHVibGlj"}`)}
	server, err := truststatehttp.OpenServer(truststatehttp.ServerOptions{Address: "127.0.0.1", Port: deliveryPort(t),
		ServerName: "feed.fixture.test", StreamID: "00000000-0000-0000-0000-00000000f002", TLS: config}, reader)
	if server != nil {
		_ = server.Close()
	}
	if err == nil || server != nil || reader.calls.Load() != 0 {
		t.Fatal("dynamic TLS config can replace the enrolled clock/profile")
	}
}
