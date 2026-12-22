//go:build linux

package podobservation_test

import (
	"bytes"
	"context"
	"crypto/x509"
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
	"syscall"
	"testing"
	"time"

	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	"pipeline-tool/internal/aprime/plan"
)

const (
	torFeed            = "Tor feed"
	torSOCKSRefused    = "SOCKS refused"
	torWrongSPKI       = "wrong feed SPKI"
	torWrongReader     = "wrong reader SPKI"
	torWrongCredential = "wrong reader certificate digest"
	torExpiredFetch    = "Tor fetch crossed publication expiry"
)

func TestTorOutcomePublicationRelayAndRunNext(t *testing.T) {
	testOutcomePublicationRelayAndRunNext(t, plan.TorExitTLS,
		[]string{torFeed, torSOCKSRefused, torWrongSPKI, torWrongReader, torWrongCredential, torExpiredFetch}, "")
}

func TestTorFollowConfigRejectsInvalidRouteBeforeClaim(t *testing.T) {
	template := filepath.Join("..", "..", "scripts", "docker-delivery", "profiles", "tor", "follow.json.example")
	config, err := bootstrap.ReadFollowConfig(template)
	if err != nil {
		t.Fatal(err)
	}
	for _, test := range []struct {
		name   string
		change func(*truststatedelivery.TorFeedConfig)
	}{
		{"missing SOCKS peer", func(c *truststatedelivery.TorFeedConfig) {
			c.SOCKSAddress = ""
			c.RouteDigest = torFeedRouteDigest(c.Endpoint, c.SOCKSAddress)
		}},
		{"wrong route digest", func(c *truststatedelivery.TorFeedConfig) { c.RouteDigest = torWorkloadFixtureDigest() }},
		{"wrong server name", func(c *truststatedelivery.TorFeedConfig) { c.TLS.ServerName = "other.fixture.test" }},
	} {
		t.Run(test.name, func(t *testing.T) {
			invalid := config
			test.change(&invalid.Fetch.Feed.Tor)
			path := filepath.Join(t.TempDir(), "follow.json")
			writeGeneratedJSON(t, path, invalid)
			if _, err := bootstrap.ReadFollowConfig(path); err == nil {
				t.Fatal("worker accepted an invalid Tor route before opening its queue")
			}
		})
	}
}

func TestTorReaderCertificateWindow(t *testing.T) {
	const name = "feed.fixture.test"
	const endpoint = "https://" + name
	const streamID = "b5000000-1111-1111-1111-111111111111"
	identity, err := securetls.New(truststatefixture.NewPKI(t, name).Client)
	if err != nil {
		t.Fatal(err)
	}
	leaf, err := x509.ParseCertificate(identity.Certificates[0].Certificate[0])
	if err != nil {
		t.Fatal(err)
	}
	peer, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = peer.Close() })
	address := peer.Addr().String()
	pin := torFeedRouteDigest(endpoint, address)
	route, err := torroute.Parse(endpoint, address, name, pin)
	if err != nil {
		t.Fatal(err)
	}
	now := leaf.NotBefore
	identity.Time = func() time.Time { return now }
	for _, test := range []struct {
		name string
		at   time.Time
		want bool
	}{
		{"before validity", leaf.NotBefore.Add(-time.Second), false},
		{"at NotBefore", leaf.NotBefore, true},
		{"at NotAfter", leaf.NotAfter, true},
		{"expired", leaf.NotAfter.Add(time.Second), false},
	} {
		t.Run(test.name, func(t *testing.T) {
			now = test.at
			client, err := truststatehttp.NewTorExitClient(route, streamID, identity)
			if (err == nil) != test.want || (client != nil) != test.want {
				t.Fatalf("client returned=%t, error=%v, want accepted=%t", client != nil, err, test.want)
			}
		})
	}

	now = leaf.NotBefore
	client, err := truststatehttp.NewTorExitClient(route, streamID, identity)
	if err != nil {
		t.Fatal(err)
	}
	now = leaf.NotAfter.Add(time.Second)
	var dials atomic.Int32
	ctx, cancel := context.WithTimeout(t.Context(), time.Second)
	defer cancel()
	ctx = httptrace.WithClientTrace(ctx, &httptrace.ClientTrace{
		ConnectStart: func(_, _ string) { dials.Add(1) },
	})
	if body, err := client.Fetch(ctx); err == nil || body != nil || dials.Load() != 0 {
		t.Fatalf("fetch after reader expiry returned %d bytes, error=%v, SOCKS dials=%d", len(body), err, dials.Load())
	}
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
	tor.RouteDigest = torFeedRouteDigest(tor.Endpoint, peer)
	switch mode {
	case torWrongSPKI:
		tor.TLS.LeafSPKIDigest = outcomecrypto.Digest([]byte("foreign Tor feed SPKI"))
	case torWrongCredential:
		tor.CredentialDigest = outcomecrypto.Digest([]byte("other reader certificate"))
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
	if executable := os.Getenv("APRIME_TOR_TEST_SOCKET_PROXY"); executable != "" && mode != torSOCKSRefused && mode != torWrongCredential {
		backendPort = startTorFeedTCPProxy(t, executable, backendPort)
	}
	var accepted, connects atomic.Int32
	serve := func(conn *net.TCPConn) {
		accepted.Add(1)
		if err := serveTorFeedSOCKS(conn, name, authorityPort, backendPort, mode == torSOCKSRefused, &connects); err != nil {
			t.Errorf("local SOCKS exchange: %v", err)
		}
	}

	startObserving := func() func() {
		finished, observed := make(chan struct{}), make(chan error, 1)
		go func() { observed <- observeTorConnections(proxy, finished, serve) }()
		return func() {
			close(finished)
			if err := <-observed; err != nil {
				t.Errorf("local TCP observer: %v", err)
			}
		}
	}
	stopObserving := startObserving()
	t.Cleanup(func() { stopObserving() })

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
	var phase string
	fetch := func(ctx context.Context) ([]byte, error) {
		client, err := loaded.Fetch.Feed.Open(loaded.SnapshotID(scope.Purpose))
		if err != nil {
			phase = "open_refused"
			return nil, err
		}
		body, err := client.Fetch(ctx)
		phase = "response"
		if err != nil {
			phase = "fetch_refused"
		}
		return body, err
	}
	return httptrace.WithClientTrace(ctx, trace), fetch, func(wantReads int32) {
		t.Helper()
		stopObserving()
		defer func() { stopObserving = startObserving() }()
		dials, tcp, requests, reads := socksDials.Load(), accepted.Load(), connects.Load(), feed.calls.Load()
		t.Logf("client_phase=%s socks_address=%s client_socks_dials=%d client_direct_dials=%d client_dns_start=%d proxy_tcp_accepted=%d proxy_connect=%d server_get_reads=%d",
			phase, peer, dials, directDials.Load(), lookups.Load(), tcp, requests, reads)
		if lookups.Load() != 0 || directDials.Load() != 0 {
			t.Fatalf("Tor feed attempted direct fallback: DNS=%d, non-SOCKS dials=%d", lookups.Load(), directDials.Load())
		}
		wantSOCKS, wantPhase := int32(1), "fetch_refused"
		switch mode {
		case torWrongCredential:
			wantSOCKS, wantPhase = 0, "open_refused"
		case torFeed, torExpiredFetch:
			wantSOCKS, wantPhase = wantReads, "response"
		}
		if phase != wantPhase || dials != wantSOCKS || tcp != wantSOCKS || requests != wantSOCKS || reads != wantReads {
			t.Fatalf("expected phase=%s, %d dials/accepts/CONNECTs and %d GET reads", wantPhase, wantSOCKS, wantReads)
		}
	}
}

// observeTorConnections owns accept until a snapshot is requested. Before
// returning, it polls with zero timeout until the kernel backlog is empty.
func observeTorConnections(listener *net.TCPListener, finished <-chan struct{}, serve func(*net.TCPConn)) error {
	poller, err := syscall.EpollCreate1(syscall.EPOLL_CLOEXEC)
	if err != nil {
		return err
	}
	defer syscall.Close(poller)
	raw, err := listener.SyscallConn()
	if err != nil {
		return err
	}
	var registerErr error
	if err := raw.Control(func(fd uintptr) {
		registerErr = syscall.EpollCtl(poller, syscall.EPOLL_CTL_ADD, int(fd), &syscall.EpollEvent{Events: syscall.EPOLLIN})
	}); err != nil {
		return err
	}
	if registerErr != nil {
		return registerErr
	}
	var events [1]syscall.EpollEvent
	for {
		timeoutMillis := 25
		select {
		case <-finished:
			timeoutMillis = 0
		default:
		}
		n, err := syscall.EpollWait(poller, events[:], timeoutMillis)
		if errors.Is(err, syscall.EINTR) {
			continue
		}
		if err != nil || (n == 0 && timeoutMillis == 0) {
			return err
		}
		if n > 0 {
			if err := listener.SetDeadline(time.Now().Add(4 * time.Second)); err != nil {
				return err
			}
			conn, err := listener.AcceptTCP()
			if err != nil {
				return err
			}
			serve(conn)
		}
	}
}

// Both clients finish writing before the observer starts. Only the second
// connection carries a complete SOCKS request, and neither reaches a backend.
func TestTorObserverDrainsQueuedConnections(t *testing.T) {
	listener, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	defer listener.Close()
	const name = "queued.fixture.test"
	connect := binary.BigEndian.AppendUint16(append([]byte{5, 1, 0, 5, 1, 0, 3, byte(len(name))}, name...), 443)
	for _, wire := range [][]byte{nil, connect} {
		peer, err := net.DialTCP("tcp4", nil, listener.Addr().(*net.TCPAddr))
		if err != nil {
			t.Fatal(err)
		}
		defer peer.Close()
		if _, err := peer.Write(wire); err != nil {
			t.Fatal(err)
		}
		if err := peer.CloseWrite(); err != nil {
			t.Fatal(err)
		}
	}
	finished := make(chan struct{})
	close(finished)
	var connects atomic.Int32
	accepted, incomplete := 0, 0
	serve := func(conn *net.TCPConn) {
		accepted++
		if err := serveTorFeedSOCKS(conn, name, 443, 0, true, &connects); err != nil {
			incomplete++
		}
	}
	if err := observeTorConnections(listener, finished, serve); err != nil {
		t.Fatal(err)
	}
	if accepted != 2 || incomplete != 1 || connects.Load() != 1 {
		t.Fatalf("accepted=%d incomplete=%d CONNECT=%d", accepted, incomplete, connects.Load())
	}
	t.Logf("queued_tcp=%d incomplete=%d parsed_connect=%d", accepted, incomplete, connects.Load())
	if err := observeTorConnections(listener, finished, func(conn *net.TCPConn) {
		_ = conn.Close()
		t.Error("previous client connection leaked into the next observation")
	}); err != nil {
		t.Fatal(err)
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

// serveTorFeedSOCKS owns one accepted socket and counts a CONNECT only after
// parsing its registered authority. A successful request relays opaque TLS.
func serveTorFeedSOCKS(peer *net.TCPConn, name string, port, backendPort uint16, refuse bool, connects *atomic.Int32) error {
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
	connects.Add(1)
	if refuse {
		_, err := peer.Write([]byte{5, 2, 0, 1, 0, 0, 0, 0, 0, 0})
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
