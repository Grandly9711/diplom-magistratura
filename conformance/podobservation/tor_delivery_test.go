//go:build linux

package podobservation_test

import (
	"bytes"
	"context"
	"encoding/binary"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http/httptrace"
	"os"
	"os/exec"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	"pipeline-tool/internal/aprime/plan"
)

const (
	torFeed         = "Tor feed"
	torSOCKSRefused = "SOCKS refused"
	torWrongSPKI    = "wrong feed SPKI"
	torWrongReader  = "wrong reader SPKI"
	torWrongRoute   = "wrong Tor route"
	torExpiredFetch = "Tor fetch crossed publication expiry"
)

func TestTorOutcomePublicationRelayAndRunNext(t *testing.T) {
	testOutcomePublicationRelayAndRunNext(t, plan.TorExitTLS,
		[]string{torFeed, torSOCKSRefused, torWrongSPKI, torWrongReader, torWrongRoute, torExpiredFetch}, "")
}

// torDeliveryTransport loads the run-next config and connects its real feed
// client to a synthetic SOCKS peer and the production HTTPS handler on loopback.
// The wire check distinguishes pre-dial, SOCKS and TLS refusal from delivery.
func torDeliveryTransport(t *testing.T, ctx context.Context, scope job.Scope, policy cycle.Policy,
	read func(context.Context) ([]byte, error), mode string) (context.Context, func(context.Context) ([]byte, error), func(int32)) {
	t.Helper()
	const name = "tor-feed.fixture.test"
	const authorityPort = 443
	pki := truststatefixture.NewPKI(t, name)
	proxy, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = proxy.Close() })
	ca, err := os.ReadFile(pki.Client.CAFile)
	if err != nil {
		t.Fatal(err)
	}
	cert, err := os.ReadFile(pki.Client.CertificateFile)
	if err != nil {
		t.Fatal(err)
	}
	leaf, _ := pem.Decode(cert)
	if leaf == nil {
		t.Fatal("missing fixture reader certificate")
	}

	peer := proxy.Addr().String()
	tor := truststatedelivery.TorFeedConfig{
		Endpoint: "https://" + name, SOCKSAddress: peer,
		CADigest: outcomecrypto.Digest(ca), CredentialDigest: outcomecrypto.Digest(leaf.Bytes), TLS: pki.Client,
	}
	tor.RouteDigest = outcomecrypto.Digest([]byte("aprime/tor-exit-route/v1\n" + tor.Endpoint + "\n" + peer))
	switch mode {
	case torWrongSPKI:
		tor.TLS.LeafSPKIDigest = outcomecrypto.Digest([]byte("foreign Tor feed SPKI"))
	case torWrongRoute:
		tor.RouteDigest = torWorkloadFixtureDigest()
	}
	config := bootstrap.FollowConfig{
		Version: "aprime-pod-trust-state-follow/v2", Policy: policy,
		Fetch: truststatedelivery.PodFetchConfig{Version: "aprime-pod-trust-state-fetch/v2",
			Feed: truststatedelivery.PodFeedConfig{Profile: plan.TorExitTLS, Tor: tor}},
	}
	config.Fetch.Consumer.Version = "aprime-pod-outcome-current/v2"
	config.Fetch.Consumer.Verification.Version = "aprime-pod-outcome-consumer/v2"
	config.Fetch.Consumer.Verification.Trust.Outcome.State.SnapshotID = scope.SnapshotID
	path := filepath.Join(t.TempDir(), "follow.json")
	if mode == torFeed {
		mixed := config
		mixed.Fetch.Feed.Address = "127.0.0.1"
		writeGeneratedJSON(t, path, mixed)
		if _, err := bootstrap.ReadFollowConfig(path); err == nil {
			t.Fatal("Tor feed accepted a second direct endpoint")
		}
		mixed = config
		mixed.Fetch.Feed.I2P = i2proute.Config{SAMAddress: peer}
		writeGeneratedJSON(t, path, mixed)
		if _, err := bootstrap.ReadFollowConfig(path); err == nil {
			t.Fatal("Tor feed accepted a second overlay")
		}
	}
	writeGeneratedJSON(t, path, config)
	loaded, err := bootstrap.ReadFollowConfig(path)
	if err != nil || loaded.Fetch.Feed != config.Fetch.Feed || loaded.SnapshotID(scope.Purpose) != scope.SnapshotID {
		t.Fatalf("run-next did not load the pinned Tor feed and stream: %v", err)
	}

	if mode == torWrongReader {
		pki.Server.ClientSPKIDigest = outcomecrypto.Digest([]byte("foreign reader SPKI"))
	}
	serverTLS, err := securetls.Server(pki.Server)
	if err != nil {
		t.Fatal(err)
	}
	feed := &generatedFeed{read: read}
	backendPort := startLoopbackFeed(t, truststatehttp.ServerOptions{Address: "127.0.0.1",
		AuthorityPort: authorityPort, ServerName: name, StreamID: scope.SnapshotID, TLS: serverTLS},
		feed, mode == torFeed || mode == torWrongSPKI || mode == torWrongReader || mode == torExpiredFetch)
	if executable := os.Getenv("APRIME_TOR_TEST_SOCKET_PROXY"); executable != "" && mode != torSOCKSRefused && mode != torWrongRoute {
		backendPort = startTorFeedTCPProxy(t, executable, backendPort)
	}
	done := make(chan error, 1)
	if mode != torWrongRoute {
		if err := proxy.SetDeadline(time.Now().Add(4 * time.Second)); err != nil {
			t.Fatal(err)
		}
		go func() {
			done <- serveTorFeedSOCKS(proxy, name, authorityPort, backendPort, mode == torSOCKSRefused)
		}()
	}

	var socksDials, directDials, lookups atomic.Int32
	trace := &httptrace.ClientTrace{
		DNSStart: func(httptrace.DNSStartInfo) { lookups.Add(1) },
		ConnectStart: func(_, address string) {
			if address == peer {
				socksDials.Add(1)
			} else {
				directDials.Add(1)
			}
		},
	}
	var openErr error
	fetch := func(ctx context.Context) ([]byte, error) {
		client, err := loaded.Fetch.Feed.Open(loaded.SnapshotID(scope.Purpose))
		openErr = err
		if err != nil {
			return nil, err
		}
		return client.Fetch(ctx)
	}
	return httptrace.WithClientTrace(ctx, trace), fetch, func(wantReads int32) {
		t.Helper()
		if lookups.Load() != 0 || directDials.Load() != 0 {
			t.Fatalf("Tor feed attempted direct fallback: DNS=%d, non-SOCKS dials=%d", lookups.Load(), directDials.Load())
		}
		wantSOCKS := int32(0)
		if mode != torWrongRoute {
			wantSOCKS = 1
			select {
			case err := <-done:
				if err != nil {
					t.Fatalf("local SOCKS peer did not observe the exact CONNECT: %v", err)
				}
			case <-time.After(5 * time.Second):
				t.Fatal("local SOCKS peer did not finish")
			}
		}
		if socksDials.Load() != wantSOCKS || (openErr != nil) != (mode == torWrongRoute) {
			t.Fatalf("unexpected Tor route stage: SOCKS dials=%d, capture error=%v", socksDials.Load(), openErr)
		}
		if feed.calls.Load() != wantReads {
			t.Fatalf("local mTLS feed read count = %d, want %d", feed.calls.Load(), wantReads)
		}
	}
}

// startTorFeedTCPProxy hands a loopback test socket to the real systemd
// forwarder with socket activation's descriptor contract. The child has
// only the proxy address and descriptor, with no TLS provisioning.
func startTorFeedTCPProxy(t *testing.T, executable string, backendPort uint16) uint16 {
	t.Helper()
	front, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	defer front.Close()
	fd, err := front.File()
	if err != nil {
		t.Fatal(err)
	}
	defer fd.Close()
	cmd := exec.Command("/bin/sh", "-c", `LISTEN_PID=$$; export LISTEN_PID; exec "$@"`,
		"socket-proxy", executable, "--connections-max=64", fmt.Sprintf("127.0.0.1:%d", backendPort))
	cmd.Env = []string{"LISTEN_FDS=1"}
	cmd.ExtraFiles = []*os.File{fd}
	cmd.Stderr = os.Stderr
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		_ = cmd.Process.Kill()
		_ = cmd.Wait()
	})
	return uint16(front.Addr().(*net.TCPAddr).Port)
}

// serveTorFeedSOCKS accepts one exact domain CONNECT on the test's numeric
// peer. A success relays opaque TLS to the loopback feed without resolving DNS.
func serveTorFeedSOCKS(listener *net.TCPListener, name string, port, backendPort uint16, refuse bool) error {
	peer, err := listener.AcceptTCP()
	if err != nil {
		return err
	}
	defer peer.Close()
	deadline := time.Now().Add(4 * time.Second)
	if err := peer.SetDeadline(deadline); err != nil {
		return err
	}
	var hello [3]byte
	if _, err := io.ReadFull(peer, hello[:]); err != nil || hello != [3]byte{5, 1, 0} {
		return errors.New("expected a no-auth SOCKS5 greeting")
	}
	if _, err := peer.Write([]byte{5, 0}); err != nil {
		return err
	}
	want := binary.BigEndian.AppendUint16(append([]byte{5, 1, 0, 3, byte(len(name))}, name...), port)
	request := make([]byte, len(want))
	if _, err := io.ReadFull(peer, request); err != nil || !bytes.Equal(request, want) {
		return errors.New("expected SOCKS5 CONNECT for the enrolled DNS authority")
	}
	if refuse {
		_, err = peer.Write([]byte{5, 2, 0, 1, 0, 0, 0, 0, 0, 0})
		return err
	}
	backend, err := net.DialTCP("tcp4", nil, &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1), Port: int(backendPort)})
	if err != nil {
		return err
	}
	defer backend.Close()
	if err := backend.SetDeadline(deadline); err != nil {
		return err
	}
	if _, err := peer.Write([]byte{5, 0, 0, 1, 0, 0, 0, 0, 0, 0}); err != nil {
		return err
	}
	sent := make(chan struct{})
	go func() {
		_, _ = io.Copy(backend, peer)
		_ = backend.CloseWrite()
		close(sent)
	}()
	_, _ = io.Copy(peer, backend)
	_ = peer.CloseWrite()
	<-sent
	return nil
}
