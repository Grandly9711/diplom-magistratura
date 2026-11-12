package kubeobserve

import (
	"bufio"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"encoding/base32"
	"encoding/base64"
	"fmt"
	"io"
	"net"
	"net/http"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

// serveSAMObservation uses the real adapter's control and stream sockets on
// localhost. Each supplied path is one separately charged TLS contact.
func serveSAMObservation(listener *net.TCPListener, server *tls.Config, host, destination, credential, mode string, paths []string, charged *atomic.Int32) error {
	for ordinal, path := range paths {
		if err := serveSAMContact(listener, server, host, destination, credential, mode, path, int32(ordinal+1), charged); err != nil {
			return err
		}
	}
	return nil
}

func serveSAMContact(listener *net.TCPListener, server *tls.Config, host, destination, credential, mode, path string, ordinal int32, charged *atomic.Int32) error {
	open := func() (net.Conn, *bufio.Reader, error) {
		conn, err := listener.AcceptTCP()
		if err != nil {
			return nil, nil, err
		}
		_ = conn.SetDeadline(time.Now().Add(3 * time.Second))
		reader := bufio.NewReader(conn)
		line, err := reader.ReadString('\n')
		if err == nil && line == "HELLO VERSION MIN=3.1 MAX=3.1\n" && charged.Load() == ordinal {
			if _, err = io.WriteString(conn, "HELLO REPLY RESULT=OK VERSION=3.1\n"); err == nil {
				return conn, reader, nil
			}
		}
		_ = conn.Close()
		return nil, nil, fmt.Errorf("unexpected SAM HELLO before charge %d: %v", ordinal, err)
	}
	control, ctrlReader, err := open()
	if err != nil {
		return err
	}
	defer control.Close()
	line, err := ctrlReader.ReadString('\n')
	id, ok := strings.CutPrefix(line, "SESSION CREATE STYLE=STREAM ID=")
	id, end := strings.CutSuffix(id, " DESTINATION=TRANSIENT\n")
	if err != nil || !ok || !end || id == "" {
		return fmt.Errorf("wrong STREAM session: %v", err)
	}
	if _, err = io.WriteString(control, "SESSION STATUS RESULT=OK\n"); err != nil {
		return err
	}
	stream, streamReader, err := open()
	if err != nil {
		return err
	}
	defer stream.Close()
	line, err = streamReader.ReadString('\n')
	if err != nil || line != "STREAM CONNECT ID="+id+" DESTINATION="+destination+" SILENT=false\n" {
		return fmt.Errorf("wrong SAM Destination or session: %v", err)
	}
	if mode == "SAM refused" {
		_, err = io.WriteString(stream, "STREAM STATUS RESULT=CANT_REACH_PEER\n")
	} else {
		_, err = io.WriteString(stream, "STREAM STATUS RESULT=OK\n")
		if err == nil {
			err = serveObservationTLS(stream, server, host, credential, mode, path)
		}
	}
	if err != nil {
		return err
	}
	if _, err = ctrlReader.ReadByte(); err != io.EOF {
		return fmt.Errorf("SAM control socket still open: %v", err)
	}
	return nil
}

func serveObservationTLS(stream net.Conn, server *tls.Config, host, credential, mode, path string) error {
	conn := tls.Server(stream, server)
	err := conn.Handshake()
	if mode == "wrong TLS pin" {
		if err == nil {
			return fmt.Errorf("foreign TLS accepted")
		}
		return nil
	}
	if err != nil {
		return err
	}
	req, err := http.ReadRequest(bufio.NewReader(conn))
	if err != nil {
		return err
	}
	defer req.Body.Close()
	state := conn.ConnectionState()
	if req.Method != http.MethodGet || req.URL.RequestURI() != path || req.Host != host ||
		len(state.PeerCertificates) != 1 || digest(state.PeerCertificates[0].Raw) != credential {
		return fmt.Errorf("unexpected Observe request or credential")
	}
	if mode == "redirect" {
		_, err = io.WriteString(conn, "HTTP/1.1 302 Found\r\nLocation: https://foreign.example.test/\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
	} else {
		_, err = io.WriteString(conn, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}")
	}
	return err
}

func TestI2PPodReaderChargedReads(t *testing.T) {
	t.Setenv("HTTPS_PROXY", "http://foreign.witness.test:3128")
	raw := make([]byte, 391)
	copy(raw[384:], []byte{5, 0, 4, 0, 7, 0, 4})
	destination := base64.NewEncoding("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-~").EncodeToString(raw)
	hash := sha256.Sum256(raw)
	host := strings.ToLower(base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(hash[:])) + ".b32.i2p"
	options, server, ca, credential := observePKI(t, host)
	session := pod.ObserveSession{ID: "11111111-1111-1111-1111-111111111111",
		Digest: digest([]byte("independent I2P Observe session")), CredentialDigest: credential}
	for _, test := range []struct {
		mode            string
		contacts, steps int
	}{
		{"success", 8, 8}, {"SAM refused", 1, 1}, {"wrong TLS pin", 1, 1}, {"redirect", 1, 1},
		{"charge refused", 1, 2}, {"foreign cluster", 0, 0}, {"expired challenge", 0, 1}, {"expired client", 0, 1},
	} {
		t.Run(test.mode, func(t *testing.T) {
			listener, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
			if err != nil {
				t.Fatal(err)
			}
			defer listener.Close()
			_ = listener.SetDeadline(time.Now().Add(4 * time.Second))
			sam := listener.Addr().String()
			opts := options
			if test.mode == "wrong TLS pin" {
				opts.LeafSPKIDigest = digest([]byte("foreign leaf"))
			}
			scope := obs.Scope{StoreID: "store", ClusterID: "cluster", Namespace: "lab", Deployment: "app", Container: "app",
				EndpointDigest: digest([]byte(strings.Join([]string{"aprime/i2p-destination-route/v1", "3.1", sam, destination, host, opts.LeafSPKIDigest}, "\n"))),
				LeafSPKIDigest: opts.LeafSPKIDigest}
			now := time.Now()
			if test.mode == "expired client" {
				now = now.Add(2 * time.Hour)
			}
			q := pod.Challenge{Identity: obs.Challenge{Version: pod.Version, StoreID: scope.StoreID, ClusterID: scope.ClusterID,
				APIGroup: "apps", APIResource: "deployments", Namespace: scope.Namespace, Name: scope.Deployment,
				Container: scope.Container, EndpointDigest: scope.EndpointDigest, LeafSPKIDigest: scope.LeafSPKIDigest, ExpiresAt: now.Add(time.Minute)}}
			switch test.mode {
			case "foreign cluster":
				q.Identity.ClusterID = "other"
			case "expired challenge":
				q.Identity.ExpiresAt = now
			}
			reader, err := NewI2PPodReader("https://"+host, sam, destination, opts, scope, session, ca, testSelector{}, testClock{now})
			if err != nil {
				t.Fatal(err)
			}
			for _, tampered := range []struct{ sam, destination, credential string }{
				{"127.0.0.1:1", destination, credential}, {sam, "B" + destination[1:], credential}, {sam, destination, digest([]byte("mutator certificate"))},
			} {
				pin := session
				pin.CredentialDigest = tampered.credential
				if _, err := NewI2PPodReader("https://"+host, tampered.sam, tampered.destination, opts, scope, pin, ca, testSelector{}, testClock{now}); err == nil {
					t.Fatal("foreign I2P route or credential accepted")
				}
			}
			var charged atomic.Int32
			done := make(chan error, 1)
			go func() {
				done <- serveSAMObservation(listener, server, host, destination, credential, test.mode, observePaths[:test.contacts], &charged)
			}()
			ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
			defer cancel()
			bundle, err := reader.Read(ctx, q, func(_ context.Context, ordinal int64) error {
				if n := charged.Add(1); ordinal != int64(n) || (test.mode == "charge refused" && n == 2) {
					return ErrRead
				}
				return nil
			})
			if test.mode == "success" {
				if err != nil || string(bundle.DeploymentAfter) != "{}" {
					t.Fatalf("I2P observation failed: %v", err)
				}
			} else if err == nil || bundle.Namespace != nil {
				t.Fatalf("I2P refusal retained partial evidence: %v", err)
			}
			if int(charged.Load()) != test.steps {
				t.Fatalf("wrong charged contacts: %d", charged.Load())
			}
			if err := <-done; err != nil {
				t.Fatal(err)
			}
			_ = listener.SetDeadline(time.Now().Add(15 * time.Millisecond))
			if extra, err := listener.AcceptTCP(); err == nil {
				_ = extra.Close()
				t.Fatal("unexpected additional SAM dial")
			}
		})
	}
}
