package i2proute

import (
	"bufio"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/base32"
	"encoding/base64"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
)

const testPeer = "127.0.0.1:7656"

func testDestination() (string, string) {
	raw := make([]byte, 391)
	for i := range 384 {
		raw[i] = byte(i)
	}
	copy(raw[384:], []byte{5, 0, 4, 0, 7, 0, 4})
	encoded := strings.NewReplacer("+", "-", "/", "~").Replace(base64.StdEncoding.EncodeToString(raw))
	hash := sha256.Sum256(raw)
	name := strings.ToLower(strings.TrimRight(base32.StdEncoding.EncodeToString(hash[:]), "=")) + ".b32.i2p"
	return encoded, name
}

func pinRoute(cfg Config) Config {
	pin := sha256.Sum256([]byte("aprime/i2p-destination-route/v1\n3.1\n" + cfg.SAMAddress + "\n" +
		cfg.Destination + "\n" + cfg.TLS.ServerName + "\n" + cfg.TLS.LeafSPKIDigest))
	cfg.RouteDigest = fmt.Sprintf("sha256:%x", pin)
	return cfg
}

// pki holds the captured route configuration and local TLS server settings for an I2P
// transport case. The suite can exercise the SAM handshake with a fixed authenticated
// endpoint.
type pki struct {
	cfg    Config
	server *tls.Config
}

// makePKI issues a synthetic server/client pair. The peer observes the exact
// client certificate only when the authenticated TLS handshake can complete.
func makePKI(t *testing.T, mode string) pki {
	t.Helper()
	destination, name := testDestination()
	now := time.Now()
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), IsCA: true, BasicConstraintsValid: true,
		KeyUsage: x509.KeyUsageCertSign, NotBefore: now.Add(-3 * time.Hour), NotAfter: now.Add(time.Hour)}
	makeKey := func() (ed25519.PublicKey, ed25519.PrivateKey) {
		public, key, err := ed25519.GenerateKey(rand.Reader)
		if err != nil {
			t.Fatal(err)
		}
		return public, key
	}
	caPub, caKey := makeKey()
	sign := func(leaf *x509.Certificate, public ed25519.PublicKey) []byte {
		der, err := x509.CreateCertificate(rand.Reader, leaf, ca, public, caKey)
		if err != nil {
			t.Fatal(err)
		}
		return der
	}
	caPEM := pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: sign(ca, caPub)})
	serverName, end := name, ca.NotAfter
	if mode == "foreign TLS name" {
		serverName = "foreign.b32.i2p"
	}
	if mode == "expired TLS" {
		end = now.Add(-time.Hour)
	}
	serverPub, serverKey := makeKey()
	serverDER := sign(&x509.Certificate{SerialNumber: big.NewInt(2), DNSNames: []string{serverName},
		NotBefore: ca.NotBefore, NotAfter: end, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}, serverPub)
	clientPub, clientKey := makeKey()
	clientDER := sign(&x509.Certificate{SerialNumber: big.NewInt(3), NotBefore: ca.NotBefore,
		NotAfter: ca.NotAfter, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}}, clientPub)
	clientKeyDER, err := x509.MarshalPKCS8PrivateKey(clientKey)
	if err != nil {
		t.Fatal(err)
	}
	spki, err := x509.MarshalPKIXPublicKey(serverPub)
	if err != nil {
		t.Fatal(err)
	}
	roots := x509.NewCertPool()
	if !roots.AppendCertsFromPEM(caPEM) {
		t.Fatal("invalid fixture root")
	}
	dir := t.TempDir()
	file := func(name string, data []byte) string {
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, data, 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	cfg := Config{SAMAddress: testPeer, Destination: destination, CADigest: digest(caPEM), CredentialDigest: digest(clientDER),
		TLS: securetls.Options{CAFile: file("ca.pem", caPEM),
			CertificateFile: file("client.pem", pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: clientDER})),
			KeyFile:         file("client.key", pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: clientKeyDER})),
			ServerName:      name, LeafSPKIDigest: digest(spki)}}
	if mode == "foreign TLS pin" {
		cfg.TLS.LeafSPKIDigest = digest([]byte("foreign SPKI"))
	}
	server := &tls.Config{MinVersion: tls.VersionTLS13, ClientAuth: tls.RequireAndVerifyClientCert, ClientCAs: roots,
		NextProtos:   []string{"http/1.1"},
		Certificates: []tls.Certificate{{Certificate: [][]byte{serverDER}, PrivateKey: serverKey}}}
	return pki{pinRoute(cfg), server}
}

func TestCapturePinsExactDestinationAndIdentity(t *testing.T) {
	cfg := makePKI(t, "").cfg
	if _, err := Capture(cfg); err != nil {
		t.Fatal("valid control", err)
	}
	for _, test := range []struct {
		name   string
		mutate func(*Config)
		repin  bool
	}{
		{"other SAM peer", func(c *Config) { c.SAMAddress = "127.0.0.1:7657" }, false},
		{"SAM DNS", func(c *Config) { c.SAMAddress = "sam.fixture.test:7656" }, true},
		{"other complete Destination", func(c *Config) {
			encoded := c.Destination
			c.Destination = "B" + encoded[1:]
			c.TLS.ServerName, _ = destinationName(c.Destination)
		}, false},
		{"Destination alias", func(c *Config) { c.Destination = c.TLS.ServerName }, true},
		{"missing padding", func(c *Config) { c.Destination = strings.TrimRight(c.Destination, "=") }, true},
		{"noncanonical alphabet", func(c *Config) { c.Destination = strings.ReplaceAll(c.Destination, "~", "/") }, true},
		{"newline in Destination", func(c *Config) { c.Destination = c.Destination[:5] + "\n" + c.Destination[5:] }, true},
		{"wrong certificate length", func(c *Config) {
			raw, _ := destinationEncoding.DecodeString(c.Destination)
			raw[386]++
			c.Destination = destinationEncoding.EncodeToString(raw)
		}, true},
		{"foreign TLS name", func(c *Config) { c.TLS.ServerName = "other.b32.i2p" }, true},
		{"foreign TLS pin", func(c *Config) { c.TLS.LeafSPKIDigest = digest([]byte("other SPKI")) }, false},
		{"foreign CA bytes", func(c *Config) { c.CADigest = digest([]byte("other CA")) }, false},
		{"foreign client cert", func(c *Config) { c.CredentialDigest = digest([]byte("other client")) }, false},
	} {
		t.Run(test.name, func(t *testing.T) {
			bad := cfg
			test.mutate(&bad)
			if test.repin {
				bad = pinRoute(bad)
			}
			if route, err := Capture(bad); route != nil || !errors.Is(err, ErrCapture) {
				t.Fatalf("substitution reached capture: %v", err)
			}
		})
	}
}

// samFixture acts as the local SAM peer for a selected protocol case. It records dials
// and session identity, owns the control connection and exposes completion or a stalled
// handshake to the test.
type samFixture struct {
	cfg       Config
	server    *tls.Config
	mode      string
	dials     int
	control   net.Conn
	sessionID chan string
	done      chan error
	stalled   chan struct{}
}

func wireFixture(t *testing.T, mode string) (*Route, *samFixture) {
	t.Helper()
	keys := makePKI(t, mode)
	if mode == "foreign TLS CA" {
		foreign := makePKI(t, "")
		keys.server.Certificates = foreign.server.Certificates
		// Pin the foreign leaf exactly, so the failure tests the CA check.
		leaf, err := x509.ParseCertificate(keys.server.Certificates[0].Certificate[0])
		if err != nil {
			t.Fatal(err)
		}
		keys.cfg.TLS.LeafSPKIDigest = digest(leaf.RawSubjectPublicKeyInfo)
		keys.cfg = pinRoute(keys.cfg)
	}
	r, err := Capture(keys.cfg)
	if err != nil {
		t.Fatal(err)
	}
	f := &samFixture{cfg: keys.cfg, server: keys.server, mode: mode,
		sessionID: make(chan string, 1), done: make(chan error, 2), stalled: make(chan struct{})}
	r.dial = func(_ context.Context, network, address string) (net.Conn, error) {
		if network != "tcp" || address != testPeer || f.dials == 2 {
			return nil, fmt.Errorf("unexpected dial %s %s", network, address)
		}
		near, far := net.Pipe()
		f.dials++
		if f.dials == 1 {
			f.control = far
			go func() { f.done <- f.serve(far, true) }()
		} else {
			go func() { f.done <- f.serve(far, false) }()
		}
		return near, nil
	}
	return r, f
}

func awaitEOF(reader *bufio.Reader) error {
	if _, err := reader.ReadByte(); err != io.EOF {
		return fmt.Errorf("expected peer close: %v", err)
	}
	return nil
}

func (f *samFixture) serve(conn net.Conn, control bool) error {
	defer conn.Close()
	_ = conn.SetDeadline(time.Now().Add(5 * time.Second))
	read := bufio.NewReader(conn)
	require := func(want string) error {
		got, err := read.ReadString('\n')
		if err != nil || got != want {
			return fmt.Errorf("unexpected SAM request %q, err=%v", got, err)
		}
		return nil
	}
	reply := func(line string) error {
		_, err := io.WriteString(conn, line)
		return err
	}
	if err := require("HELLO VERSION MIN=3.1 MAX=3.1\n"); err != nil {
		return err
	}
	if control {
		var failedHello string
		switch f.mode {
		case "wrong SAM version":
			failedHello = "HELLO REPLY RESULT=OK VERSION=3.2\n"
		case "duplicate result":
			failedHello = "HELLO REPLY RESULT=OK RESULT=OK VERSION=3.1\n"
		case "overlong frame":
			failedHello = strings.Repeat("x", 4096)
		}
		if failedHello != "" {
			if err := reply(failedHello); err != nil {
				return err
			}
			return awaitEOF(read)
		}
	}
	if err := reply("HELLO REPLY VERSION=3.1 RESULT=OK\r\n"); err != nil {
		return err
	}
	if control {
		request, err := read.ReadString('\n')
		if err != nil {
			return err
		}
		id, ok := strings.CutPrefix(request, "SESSION CREATE STYLE=STREAM ID=")
		if !ok {
			return errors.New("unexpected SAM session command")
		}
		id, ok = strings.CutSuffix(id, " DESTINATION=TRANSIENT\n")
		if !ok || len(id) < 20 || strings.ContainsAny(id, " \r\n\t") {
			return errors.New("invalid transient session ID")
		}
		f.sessionID <- id
		if f.mode == "session denied" {
			if err := reply("SESSION STATUS RESULT=I2P_ERROR MESSAGE=\"synthetic refusal\"\n"); err != nil {
				return err
			}
			return awaitEOF(read)
		}
		if err := reply("SESSION STATUS RESULT=OK DESTINATION=opaqueTransientKey\n"); err != nil {
			return err
		}
		err = awaitEOF(read)
		if f.mode == "closed control" && errors.Is(conn.SetDeadline(time.Time{}), io.ErrClosedPipe) {
			return nil
		}
		return err
	}

	id := <-f.sessionID
	if err := require("STREAM CONNECT ID=" + id + " DESTINATION=" + f.cfg.Destination + " SILENT=false\n"); err != nil {
		return err
	}
	switch f.mode {
	case "stream denied", "ambiguous stream reply":
		line := "STREAM STATUS RESULT=CANT_REACH_PEER\n"
		if f.mode == "ambiguous stream reply" {
			line = "STREAM STATUS RESULT=OK DESTINATION=foreign\n"
		}
		if err := reply(line); err != nil {
			return err
		}
		return awaitEOF(read)
	case "cancel setup":
		close(f.stalled)
		return awaitEOF(read)
	}
	if err := reply("STREAM STATUS RESULT=OK\n"); err != nil {
		return err
	}
	tlsPeer := tls.Server(conn, f.server)
	err := tlsPeer.Handshake()
	if strings.HasPrefix(f.mode, "foreign TLS") || f.mode == "expired TLS" {
		if err == nil {
			return errors.New("untrusted TLS handshake succeeded")
		}
		return nil
	}
	if err != nil {
		return err
	}
	state := tlsPeer.ConnectionState()
	if state.ServerName != f.cfg.TLS.ServerName || state.Version != tls.VersionTLS13 ||
		len(state.PeerCertificates) != 1 || digest(state.PeerCertificates[0].Raw) != f.cfg.CredentialDigest {
		return errors.New("wrong TLS identity in peer transcript")
	}
	data := bufio.NewReader(tlsPeer)
	if f.mode != "closed control" {
		value, err := data.ReadString('\n')
		if err != nil || value != "probe\n" {
			return fmt.Errorf("unexpected authenticated stream data: %v", err)
		}
		if _, err = io.WriteString(tlsPeer, "observed\n"); err != nil {
			return err
		}
	}
	return awaitEOF(data)
}

func (f *samFixture) finish(t *testing.T, count int) {
	t.Helper()
	if f.dials != count {
		t.Errorf("expected %d SAM connections, saw %d", count, f.dials)
	}
	for range f.dials {
		select {
		case err := <-f.done:
			if err != nil {
				t.Error(err)
			}
		case <-time.After(6 * time.Second):
			t.Fatal("SAM socket was not released")
		}
	}
}

func TestSAMTLSStreamOwnsControlSession(t *testing.T) {
	t.Setenv("HTTPS_PROXY", "http://foreign.fixture.test:3128")
	for _, mode := range []string{"success", "closed control"} {
		t.Run(mode, func(t *testing.T) {
			r, f := wireFixture(t, mode)
			ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
			conn, err := r.DialTLSContext(ctx, "tcp", r.target)
			cancel()
			if err != nil {
				t.Fatal(err)
			}
			defer conn.Close()
			if _, ok := conn.(*tls.Conn); !ok {
				t.Fatal("caller did not receive a native TLS connection")
			}
			_ = conn.SetDeadline(time.Now().Add(2 * time.Second))
			if mode == "closed control" {
				_ = f.control.Close()
				if _, err = conn.Read(make([]byte, 1)); err != io.EOF && !errors.Is(err, io.ErrClosedPipe) {
					t.Fatalf("data stream remained open after control loss: %v", err)
				}
			} else {
				if _, err = io.WriteString(conn, "probe\n"); err != nil {
					t.Fatal(err)
				}
				if line, err := bufio.NewReader(conn).ReadString('\n'); err != nil || line != "observed\n" {
					t.Fatalf("TLS stream response %q, %v", line, err)
				}
				if err = conn.Close(); err != nil {
					t.Fatal(err)
				}
			}
			f.finish(t, 2)
		})
	}
}

func TestSAMAndTLSRefuseBeforeReturningStream(t *testing.T) {
	for _, test := range []struct {
		mode  string
		dials int
	}{
		{"wrong SAM version", 1}, {"duplicate result", 1}, {"overlong frame", 1}, {"session denied", 1},
		{"stream denied", 2}, {"ambiguous stream reply", 2}, {"foreign TLS name", 2}, {"foreign TLS pin", 2}, {"foreign TLS CA", 2}, {"expired TLS", 2},
		{"cancel setup", 2},
	} {
		t.Run(test.mode, func(t *testing.T) {
			r, f := wireFixture(t, test.mode)
			ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
			defer cancel()
			if test.mode == "cancel setup" {
				go func() {
					select {
					case <-ctx.Done():
					case <-f.stalled:
						cancel()
					}
				}()
			}
			conn, err := r.DialTLSContext(ctx, "tcp", r.target)
			if conn != nil || !errors.Is(err, ErrOpen) {
				t.Fatalf("failed peer yielded a connection: %v", err)
			}
			f.finish(t, test.dials)
		})
	}
}

func TestDialRefusesForeignHTTPSAuthorityBeforeSAM(t *testing.T) {
	r, f := wireFixture(t, "")
	for _, input := range []struct{ network, target string }{
		{"udp", r.target}, {"tcp", "other.b32.i2p:443"}, {"tcp", f.cfg.TLS.ServerName + ":8443"},
		{"tcp", "127.0.0.1:443"}, {"tcp", f.cfg.TLS.ServerName}, {"tcp", strings.ToUpper(r.target)},
	} {
		if conn, err := r.DialTLSContext(context.Background(), input.network, input.target); conn != nil || !errors.Is(err, ErrOpen) {
			t.Fatal("foreign target accepted")
		}
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if conn, err := r.DialTLSContext(ctx, "tcp", r.target); conn != nil || !errors.Is(err, ErrOpen) {
		t.Fatal("canceled request accepted")
	}
	f.finish(t, 0)
}
