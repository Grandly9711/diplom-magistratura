package observationmatch_test

import (
	"bufio"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/base32"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	follow "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	delivery "pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	"pipeline-tool/internal/aprime/plan"
)

// serveFeedSAM checks the SAM session and Destination then forwards the opaque
// TLS stream to the real feed server. All sockets are local test fixtures.
func serveFeedSAM(listener *net.TCPListener, destination, backend string, refuse bool) error {
	open := func() (net.Conn, *bufio.Reader, error) {
		conn, err := listener.AcceptTCP()
		if err != nil {
			return nil, nil, err
		}
		_ = conn.SetDeadline(time.Now().Add(4 * time.Second))
		reader := bufio.NewReader(conn)
		line, err := reader.ReadString('\n')
		if err != nil || line != "HELLO VERSION MIN=3.1 MAX=3.1\n" {
			_ = conn.Close()
			return nil, nil, fmt.Errorf("wrong SAM HELLO: %q %v", line, err)
		}
		if _, err = io.WriteString(conn, "HELLO REPLY RESULT=OK VERSION=3.1\n"); err != nil {
			_ = conn.Close()
			return nil, nil, err
		}
		return conn, reader, nil
	}
	control, reader, err := open()
	if err != nil {
		return err
	}
	defer control.Close()
	line, err := reader.ReadString('\n')
	session, start := strings.CutPrefix(line, "SESSION CREATE STYLE=STREAM ID=")
	session, end := strings.CutSuffix(session, " DESTINATION=TRANSIENT\n")
	if err != nil || !start || !end || session == "" {
		return fmt.Errorf("wrong SAM session: %q %v", line, err)
	}
	if _, err = io.WriteString(control, "SESSION STATUS RESULT=OK\n"); err != nil {
		return err
	}
	stream, reader, err := open()
	if err != nil {
		return err
	}
	defer stream.Close()
	line, err = reader.ReadString('\n')
	if err != nil || line != "STREAM CONNECT ID="+session+" DESTINATION="+destination+" SILENT=false\n" {
		return fmt.Errorf("wrong SAM stream or Destination: %q %v", line, err)
	}
	if refuse {
		_, err = io.WriteString(stream, "STREAM STATUS RESULT=CANT_REACH_PEER\n")
		return err
	}
	peer, err := net.DialTimeout("tcp4", backend, time.Second)
	if err != nil {
		return err
	}
	defer peer.Close()
	_ = peer.SetDeadline(time.Now().Add(4 * time.Second))
	if _, err = io.WriteString(stream, "STREAM STATUS RESULT=OK\n"); err != nil {
		return err
	}
	sent := make(chan struct{})
	go func() {
		_, _ = io.Copy(peer, reader)
		_ = peer.(*net.TCPConn).CloseWrite()
		close(sent)
	}()
	_, _ = io.Copy(stream, peer)
	_ = stream.Close()
	<-sent
	return nil
}

func TestI2PFeedFetchPinsSAMTLSAndStream(t *testing.T) {
	raw := make([]byte, 391)
	raw[0] = 7
	copy(raw[384:], []byte{5, 0, 4, 0, 7, 0, 4})
	destination := base64.NewEncoding("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-~").EncodeToString(raw)
	d := sha256.Sum256(raw)
	name := strings.ToLower(base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(d[:])) + ".b32.i2p"
	const sid = "ac000000-1111-1111-1111-111111111111"

	for _, mode := range []string{"exact", "claimed follower", "wrong TLS key", "wrong reader key", "wrong stream", "unreachable Destination"} {
		t.Run(mode, func(t *testing.T) {
			pki := newDeliveryPKI(t, name)
			if mode == "wrong reader key" {
				pki.server.ClientSPKIDigest = (trustcheckpointfile.Codec{}).Digest([]byte("foreign reader SPKI"))
			}
			feed := &deliveryReader{body: []byte("{\"Envelope\":\"test\"}")}
			port := startDeliveryServerAt(t, pki, sid, feed, 443)
			sam, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
			if err != nil {
				t.Fatal(err)
			}
			defer sam.Close()
			_ = sam.SetDeadline(time.Now().Add(4 * time.Second))
			ca, err := os.ReadFile(pki.client.CAFile)
			if err != nil {
				t.Fatal(err)
			}
			cert, err := os.ReadFile(pki.client.CertificateFile)
			if err != nil {
				t.Fatal(err)
			}
			block, _ := pem.Decode(cert)
			if block == nil {
				t.Fatal("fixture certificate")
			}
			hash := (trustcheckpointfile.Codec{}).Digest
			i2p := i2proute.Config{SAMAddress: sam.Addr().String(), Destination: destination, CADigest: hash(ca), CredentialDigest: hash(block.Bytes), TLS: pki.client}
			stream := sid
			switch mode {
			case "wrong TLS key":
				i2p.TLS.LeafSPKIDigest = hash([]byte("foreign SPKI"))
			case "wrong stream":
				stream = "ab000000-1111-1111-1111-111111111111"
			}
			i2p.RouteDigest = hash([]byte(strings.Join([]string{"aprime/i2p-destination-route/v1", "3.1", i2p.SAMAddress, destination, name, i2p.TLS.LeafSPKIDigest}, "\n")))
			config := delivery.PodFeedConfig{Profile: plan.I2PDestinationTLS, I2P: i2p}
			mixed := config
			mixed.Address = "127.0.0.1"
			if mixed.Valid() {
				t.Fatal("I2P configuration allowed a second direct endpoint")
			}
			client, err := config.Open(stream)
			if err != nil {
				t.Fatal(err)
			}
			done := make(chan error, 1)
			go func() {
				done <- serveFeedSAM(sam, destination, net.JoinHostPort("127.0.0.1", strconv.Itoa(int(port))), mode == "unreachable Destination")
			}()
			ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
			defer cancel()
			var got []byte
			var fetchErr error
			if mode == "claimed follower" {
				checkClaimedI2PFollow(t, ctx, config, sid)
			} else {
				got, fetchErr = client.Fetch(ctx)
			}
			if err := <-done; err != nil {
				t.Fatal(err)
			}
			if mode == "claimed follower" {
				if feed.calls.Load() != 1 {
					t.Fatal("claimed follower did not read its pinned I2P feed once")
				}
			} else if mode == "exact" {
				if fetchErr != nil || !bytes.Equal(got, feed.body) || feed.calls.Load() != 1 {
					t.Fatalf("I2P feed failed: calls=%d error=%v", feed.calls.Load(), fetchErr)
				}
			} else if fetchErr == nil || len(got) != 0 || feed.calls.Load() != 0 {
				t.Fatalf("untrusted I2P route released a feed response: calls=%d error=%v", feed.calls.Load(), fetchErr)
			}
		})
	}
}

// checkClaimedI2PFollow exercises the same config loader and follower used by
// run-next. This transport-only fixture has no consumer roots, so it must reach
// exactly one adoption attempt and end before opening a floor connection.
func checkClaimedI2PFollow(t *testing.T, ctx context.Context, feed delivery.PodFeedConfig, sid string) {
	t.Helper()
	config := map[string]any{
		"Version": "aprime-pod-trust-state-follow/v2",
		"Policy":  cycle.Policy{MaxAttempts: 1, DelayMilliseconds: 1, MaxElapsedMilliseconds: 3000, AttemptMilliseconds: 2000},
		"Fetch": map[string]any{
			"Version": "aprime-pod-trust-state-fetch/v2",
			"Consumer": map[string]any{
				"Version": "aprime-pod-outcome-current/v2",
				"Verification": map[string]any{
					"Version": "aprime-pod-outcome-consumer/v2",
					"Trust":   map[string]any{"Outcome": map[string]any{"State": map[string]string{"SnapshotID": sid}}},
				},
			},
		},
	}
	path := filepath.Join(t.TempDir(), "follow.json")
	save := func(selected delivery.PodFeedConfig) {
		t.Helper()
		config["Fetch"].(map[string]any)["Feed"] = selected
		b, err := json.Marshal(config)
		if err != nil {
			t.Fatal(err)
		}
		if err = os.WriteFile(path, b, 0600); err != nil {
			t.Fatal(err)
		}
	}
	save(delivery.PodFeedConfig{Address: "127.0.0.1", Port: 8443})
	if direct, err := follow.ReadFollowConfig(path); err != nil || direct.Fetch.Feed.Address != "127.0.0.1" {
		t.Fatal("run-next rejected the existing direct config", err)
	}
	mixed := feed
	mixed.Port = 443
	save(mixed)
	if _, err := follow.ReadFollowConfig(path); err == nil {
		t.Fatal("run-next accepted mixed feed configuration")
	}
	save(feed)
	loaded, err := follow.ReadFollowConfig(path)
	if err != nil {
		t.Fatal("run-next refused an I2P feed configuration", err)
	}
	now := time.Now().UTC()
	pin := current.DeliveryPin{Purpose: current.Outcome, SnapshotID: sid, Status: "revoked", Epoch: 2, Revision: 2,
		EnvelopeDigest: (trustcheckpointfile.Codec{}).Digest([]byte("fixture")), IssuedAt: now, NotAfter: now.Add(30 * time.Second)}
	var diagnostics bytes.Buffer
	result, err := follow.FollowDelivery(ctx, loaded, pin, &diagnostics)
	if err != cycle.ErrCycle || result != (current.Receipt{}) ||
		strings.Count(diagnostics.String(), "adoption-started") != 1 ||
		!strings.Contains(diagnostics.String(), "adoption-rejected-or-uncertain") {
		t.Fatalf("claimed I2P follower did not reach its one adoption: %v %s", err, &diagnostics)
	}
}
