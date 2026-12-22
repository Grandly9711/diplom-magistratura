package kubeobserve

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
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
	obs "pipeline-tool/internal/aprime/application/observation"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

const (
	torHost   = "api.witness.test"
	torOrigin = "https://" + torHost + ":6443"
	torSOCKS  = "127.0.0.1:9050"
)

// testClock supplies the fixed observation instant for Tor reader tests so the route and
// client identity can be varied under the same time assumptions.
type testClock struct{ now time.Time }

func (c testClock) Now(context.Context) (time.Time, error) { return c.now, nil }

// testSelector supplies predetermined workload names to the Pod reader so the test can
// measure its scoped Tor reads against known fixture endpoints.
type testSelector struct{}

func (testSelector) Select(pod.Challenge, pod.Bundle) (pod.Names, error) {
	return pod.Names{ReplicaSet: "app-rs", Pod: "app-pod"}, nil
}

// This local PKI presents different keys for the server and Observe client.
func observePKI(t *testing.T, host string) (securetls.Options, *tls.Config, string, string) {
	t.Helper()
	pair := func() (ed25519.PublicKey, ed25519.PrivateKey) {
		pub, key, err := ed25519.GenerateKey(rand.Reader)
		if err != nil {
			t.Fatal(err)
		}
		return pub, key
	}
	now := time.Now()
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour),
		IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	caPub, caKey := pair()
	sign := func(c *x509.Certificate, pub ed25519.PublicKey) []byte {
		der, err := x509.CreateCertificate(rand.Reader, c, ca, pub, caKey)
		if err != nil {
			t.Fatal(err)
		}
		return der
	}
	caDER := sign(ca, caPub)
	serverPub, serverKey := pair()
	serverDER := sign(&x509.Certificate{SerialNumber: big.NewInt(2), DNSNames: []string{host}, NotBefore: ca.NotBefore,
		NotAfter: ca.NotAfter, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}, serverPub)
	clientPub, clientKey := pair()
	clientDER := sign(&x509.Certificate{SerialNumber: big.NewInt(3), NotBefore: ca.NotBefore, NotAfter: ca.NotAfter,
		ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}}, clientPub)
	keyDER, err := x509.MarshalPKCS8PrivateKey(clientKey)
	if err != nil {
		t.Fatal(err)
	}
	spki, err := x509.MarshalPKIXPublicKey(serverPub)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	write := func(name, typ string, der []byte) (string, []byte) {
		b := pem.EncodeToMemory(&pem.Block{Type: typ, Bytes: der})
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, b, 0600); err != nil {
			t.Fatal(err)
		}
		return path, b
	}
	caPath, caPEM := write("ca.pem", "CERTIFICATE", caDER)
	certPath, _ := write("observe.pem", "CERTIFICATE", clientDER)
	keyPath, _ := write("observe.key", "PRIVATE KEY", keyDER)
	roots := x509.NewCertPool()
	if !roots.AppendCertsFromPEM(caPEM) {
		t.Fatal("test root")
	}
	return securetls.Options{CAFile: caPath, CertificateFile: certPath, KeyFile: keyPath, ServerName: host, LeafSPKIDigest: digest(spki)},
		&tls.Config{MinVersion: tls.VersionTLS13, ClientAuth: tls.RequireAndVerifyClientCert, ClientCAs: roots, NextProtos: []string{"http/1.1"},
			Certificates: []tls.Certificate{{Certificate: [][]byte{serverDER}, PrivateKey: serverKey}}},
		digest(caPEM), digest(clientDER)
}

func observePipe(raw net.Conn, server *tls.Config, path, credential, mode string) error {
	defer raw.Close()
	_ = raw.SetDeadline(time.Now().Add(3 * time.Second))
	check := func(want []byte) error {
		got := make([]byte, len(want))
		if _, err := io.ReadFull(raw, got); err != nil || !bytes.Equal(got, want) {
			return fmt.Errorf("SOCKS bytes %x, expected %x: %v", got, want, err)
		}
		return nil
	}
	if err := check([]byte{5, 1, 0}); err != nil {
		return err
	}
	if _, err := raw.Write([]byte{5, 0}); err != nil {
		return err
	}
	connect := append([]byte{5, 1, 0, 3, byte(len(torHost))}, torHost...)
	if err := check(append(connect, 0x19, 0x2b)); err != nil {
		return err
	}
	reply := []byte{5, 0, 0, 1, 0, 0, 0, 0, 0, 0}
	if mode == "SOCKS denied" {
		reply[1] = 2
		_, err := raw.Write(reply[:4])
		return err
	}
	if _, err := raw.Write(reply); err != nil {
		return err
	}
	conn := tls.Server(raw, server)
	if err := conn.Handshake(); err != nil {
		if mode == "foreign TLS" {
			return nil
		}
		return err
	}
	if mode == "foreign TLS" {
		return fmt.Errorf("foreign TLS completed")
	}
	request, err := http.ReadRequest(bufio.NewReader(conn))
	if err != nil {
		return err
	}
	if request.Method != "GET" || request.URL.RequestURI() != path || request.Host != torHost+":6443" ||
		digest(conn.ConnectionState().PeerCertificates[0].Raw) != credential {
		return fmt.Errorf("wrong exact Observe GET or credential: %s %s %s", request.Method, request.URL, request.Host)
	}
	if mode == "redirect" {
		_, err = io.WriteString(conn, "HTTP/1.1 302 Found\r\nLocation: https://foreign.witness.test/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
	} else {
		_, err = io.WriteString(conn, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}")
	}
	return err
}

var observePaths = []string{"/api/v1/namespaces/lab", "/api/v1/namespaces/lab/serviceaccounts/app-runtime",
	"/apis/apps/v1/namespaces/lab/deployments/app", "/apis/apps/v1/namespaces/lab/replicasets?labelSelector=app%3Dapp",
	"/api/v1/namespaces/lab/pods?labelSelector=app%3Dapp", "/apis/apps/v1/namespaces/lab/replicasets/app-rs",
	"/api/v1/namespaces/lab/pods/app-pod", "/apis/apps/v1/namespaces/lab/deployments/app"}

func TestTorPodReaderFixedChargedGETs(t *testing.T) {
	t.Setenv("HTTPS_PROXY", "http://foreign.witness.test:3128")
	options, tlsServer, ca, credential := observePKI(t, torHost)
	scope := obs.Scope{Namespace: "lab", Deployment: "app", Container: "app",
		EndpointDigest: digest([]byte("aprime/tor-exit-route/v1\n" + torOrigin + "\n" + torSOCKS)), LeafSPKIDigest: options.LeafSPKIDigest}
	session := pod.ObserveSession{ID: "11111111-1111-1111-1111-111111111111", Digest: digest([]byte("Observe session")), CredentialDigest: credential}
	paths := observePaths
	for _, mode := range []string{"success", "SOCKS denied", "foreign TLS", "redirect", "foreign challenge", "expired challenge", "charge refused", "foreign credential", "foreign CA", "foreign SOCKS"} {
		t.Run(mode, func(t *testing.T) {
			opts, s, pin, caPin, socks := options, scope, session, ca, torSOCKS
			switch mode {
			case "foreign TLS":
				opts.LeafSPKIDigest = digest([]byte("wrong server SPKI"))
				s.LeafSPKIDigest = opts.LeafSPKIDigest
			case "foreign credential":
				pin.CredentialDigest = digest([]byte("wrong credential"))
			case "foreign CA":
				caPin = digest([]byte("wrong CA"))
			case "foreign SOCKS":
				socks = "127.0.0.1:9051"
			}
			now := time.Now()
			reader, err := NewTorPodReader(torOrigin, socks, opts, s, pin, caPin, testSelector{}, testClock{now})
			if strings.HasPrefix(mode, "foreign ") && mode != "foreign TLS" && mode != "foreign challenge" {
				if reader != nil || err == nil {
					t.Fatal("substitution passed capture")
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			q := pod.Challenge{Identity: obs.Challenge{Version: pod.Version, APIGroup: "apps", APIResource: "deployments", Namespace: s.Namespace,
				Name: s.Deployment, Container: s.Container, EndpointDigest: s.EndpointDigest, LeafSPKIDigest: s.LeafSPKIDigest, ExpiresAt: now.Add(time.Minute)}}
			if mode == "foreign challenge" {
				q.Identity.Name = "other"
			}
			if mode == "expired challenge" {
				q.Identity.ExpiresAt = now
			}
			var contacts, charged int
			proxyDone := make(chan error, len(paths))
			reader.overlay.dialer.(*torClient).dial = func(_ context.Context, network, address string) (net.Conn, error) {
				if network != "tcp" || address != torSOCKS || contacts >= len(paths) || charged != contacts+1 {
					return nil, fmt.Errorf("unexpected dial %s %s after charge %d", network, address, charged)
				}
				local, peer := net.Pipe()
				path := paths[contacts]
				contacts++
				go func() { proxyDone <- observePipe(peer, tlsServer, path, credential, mode) }()
				return local, nil
			}
			b, err := reader.Read(context.Background(), q, func(_ context.Context, ordinal int64) error {
				if mode == "charge refused" {
					return ErrRead
				}
				if ordinal != int64(charged+1) {
					t.Fatalf("ordinal %d after %d", ordinal, charged)
				}
				charged++
				return nil
			})
			for i := 0; i < contacts; i++ {
				if err := <-proxyDone; err != nil {
					t.Fatal(err)
				}
			}
			switch mode {
			case "success":
				if err != nil || contacts != 8 || charged != 8 || string(b.DeploymentAfter) != "{}" {
					t.Fatalf("charged=%d contacts=%d last=%q err=%v", charged, contacts, b.DeploymentAfter, err)
				}
			case "foreign challenge", "expired challenge", "charge refused":
				if err == nil || contacts != 0 {
					t.Fatalf("invalid challenge/charge gave %d contacts: %v", contacts, err)
				}
			default:
				if err == nil || contacts != 1 || charged != 1 || b.Namespace != nil {
					t.Fatalf("failed route retried or retained partial facts: charged=%d contacts=%d err=%v", charged, contacts, err)
				}
			}
		})
	}
}
